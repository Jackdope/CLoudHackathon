# Serverless Image Moderation (AWS)

A compact demo: users upload an image from a web page, the backend stores it in **S3**, runs **Amazon Rekognition** `DetectModerationLabels`, saves the outcome in **DynamoDB**, and returns **Approved** or **Rejected**. **API Gateway** exposes the HTTPS API; **CloudWatch Logs** capture Lambda execution logs.

**Time to build:** about 1–2 hours (faster with [AWS SAM](#deployment-option-a-aws-sam-recommended) deploy).

---

## System architecture

```mermaid
flowchart LR
  subgraph client [Browser]
    FE[HTML / CSS / JavaScript]
  end
  subgraph aws [AWS Cloud]
    APIGW[API Gateway REST]
    L[Lambda]
    S3[(S3 Bucket)]
    REK[Rekognition]
    DDB[(DynamoDB)]
    CW[CloudWatch Logs]
  end
  FE -->|HTTPS POST JSON base64| APIGW
  APIGW --> L
  L -->|PutObject| S3
  L -->|DetectModerationLabels| REK
  L -->|PutItem| DDB
  L --> CW
  L -->|JSON response| APIGW
  APIGW --> FE
```

**Request flow (synchronous, best for live demos):**

1. User selects an image; the frontend encodes it as Base64 and `POST`s JSON to `https://.../prod/moderate`.
2. **API Gateway** invokes **Lambda** with the JSON body.
3. Lambda decodes the image, uploads to **S3** under `uploads/{uuid}.jpg` (or `.png`, etc.).
4. Lambda calls **Rekognition** with the same bytes (no extra S3 permission needed for `Image.Bytes`).
5. If any moderation label passes the confidence rules → **Rejected**; otherwise **Approved**.
6. Lambda writes one item to **DynamoDB** and returns `{ status, moderationLabels, imageId, ... }` to the browser.

**Why not only an S3 event trigger?** You *can* add a second Lambda on `s3:ObjectCreated` for async processing, but then the uploader must poll another API or use WebSockets to get the result. This project uses **one Lambda** behind API Gateway so the UI gets an immediate answer—better for a classroom demo.

**CloudWatch:** Lambda automatically writes to log groups `/aws/lambda/<function-name>` (search **CloudWatch → Log groups**).

---

## Project layout

| Path | Purpose |
|------|---------|
| `lambda/handler.py` | Lambda: S3 upload, Rekognition, DynamoDB, JSON response |
| `template.yaml` | AWS SAM: API, Lambda, S3, DynamoDB, IAM |
| `frontend/` | Static site: upload UI + `config.js` for API URL |
| `infrastructure/*.json` | Reference IAM JSON for manual console setup |

---

## Limits (important for demos)

| Limit | Typical value |
|--------|----------------|
| API Gateway + Lambda proxy payload | **~6 MB** request (stay under with normal phone photos) |
| Rekognition image bytes | **5 MB** max |
| Rekognition moderation | Charges apply; see [pricing](https://aws.amazon.com/rekognition/pricing/) |

Use resized JPEGs if uploads fail.

---

## DynamoDB table structure

**Table name:** e.g. `ModerationResults` (SAM uses `ModerationResultsTable`).

| Attribute | Type | Key | Description |
|-----------|------|-----|-------------|
| `imageId` | String | Partition key | UUID for the upload |
| `s3Key` | String | | e.g. `uploads/{uuid}.jpg` |
| `s3Bucket` | String | | Bucket name |
| `status` | String | | `Approved` or `Rejected` |
| `moderationLabels` | List (maps) | | `Name`, `ParentName`, `Confidence` |
| `createdAt` | String | | ISO-8601 UTC |
| `rekognitionModelVersion` | String | | From API response |

**Billing:** `PAY_PER_REQUEST` (on-demand) is ideal for demos.

---

## IAM roles and policies

### Lambda execution role (trust)

Lambda must trust `lambda.amazonaws.com` (see `infrastructure/lambda-trust-policy.json`).

### Permissions the Lambda needs

| Service | Actions | Resource |
|---------|---------|----------|
| S3 | `s3:PutObject` (and optionally `s3:GetObject`) | `arn:aws:s3:::BUCKET_NAME/uploads/*` |
| Rekognition | `rekognition:DetectModerationLabels` | `*` (no resource ARN for this API) |
| DynamoDB | `dynamodb:PutItem`, `GetItem` (if you add read later) | table ARN |
| Logs | `logs:CreateLogGroup`, `CreateLogStream`, `PutLogEvents` | `arn:aws:logs:*:*:*` |

Replace placeholders in `infrastructure/lambda-inline-policy.json` with your bucket, table, region, and account ID.

**SAM** (`template.yaml`) attaches equivalent policies via `S3CrudPolicy`, `DynamoDBCrudPolicy`, and an inline `rekognition:DetectModerationLabels` statement.

---

## Step-by-step AWS setup (console)

Use one Region consistently (e.g. **us-east-1**—widest service support, good for student accounts).

### 1. S3 bucket

1. **S3 → Create bucket**
2. Name: globally unique (e.g. `moderation-demo-yourname-2026`)
3. Block Public Access: **On** (keep bucket private)
4. Default encryption: **SSE-S3**
5. Create bucket

Note the bucket name for Lambda env `BUCKET_NAME`.

### 2. DynamoDB table

1. **DynamoDB → Create table**
2. Table name: `ModerationResults`
3. Partition key: `imageId` (String)
4. Table settings: **On-demand**
5. Create

### 3. Lambda function

1. **Lambda → Create function**
2. Name: `image-moderation`
3. Runtime: **Python 3.12** (or 3.11)
4. Architecture: **x86_64**
5. Execution role: **Create new role** with basic Lambda permissions (SAM adds the rest; in console add inline policy from `infrastructure/lambda-inline-policy.json` adjusted for your ARNs)
6. Upload code: zip `handler.py` as `handler.py` at root of zip, or paste from `lambda/handler.py`
7. Handler: `handler.lambda_handler`
8. Environment variables:

   | Key | Example value |
   |-----|----------------|
   | `BUCKET_NAME` | your bucket |
   | `TABLE_NAME` | `ModerationResults` |
   | `MIN_CONFIDENCE` | `50` |
   | `STRICT_MODE` | `true` |

   - **`STRICT_MODE=true`:** any moderation label returned above `MIN_CONFIDENCE` → **Rejected** (strict demo).
   - **`STRICT_MODE=false`:** only certain categories (see `handler.py`) reject.

9. Timeout: **30 s**; Memory: **512 MB**

### 4. API Gateway (REST)

1. **API Gateway → Create API → REST API (build)**
2. **Actions → Create Resource** `moderate`
3. **Create Method** `POST` on `/moderate`
   - Integration type: **Lambda**
   - Lambda proxy integration: **Yes**
   - Lambda: `image-moderation`
4. **Enable CORS** on `/moderate` (or OPTIONS method): allow `POST`, `OPTIONS`, header `Content-Type`, origin `*` (demo only)
5. **Deploy API** to stage `prod`
6. Copy invoke URL: `https://xxxxxxxx.execute-api.region.amazonaws.com/prod`

### 5. Connect frontend

1. Open `frontend/config.js`
2. Set:

   ```javascript
   window.API_BASE_URL = "https://xxxxxxxx.execute-api.region.amazonaws.com/prod";
   ```

3. Serve the folder with any static server (browsers often block `file://` fetches to APIs):

   ```bash
   cd frontend
   npx --yes serve -p 3000
   ```

   Open `http://localhost:3000`.

---

## Deployment option A: AWS SAM (recommended)

Prerequisites: [AWS SAM CLI](https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/install-sam-cli.html), [AWS CLI](https://docs.aws.amazon.com/cli/latest/userguide/getting-started-install.html) configured (`aws configure`).

```bash
cd image-moderation-demo
sam build
sam deploy --guided
```

Answer prompts: stack name, region, confirm IAM changes. After deploy, copy **ApiUrl** from outputs, set `API_BASE_URL` in `frontend/config.js` to that value **without** `/moderate` (the app appends `/moderate`).

---

## Deployment option B: ZIP upload (student accounts)

1. Zip the contents of `lambda/` so `handler.py` is at the root of the zip:

   ```powershell
   cd C:\Users\austi\image-moderation-demo\lambda
   Compress-Archive -Path handler.py -DestinationPath ..\function.zip -Force
   ```

2. Lambda console → **Upload from** → `.zip file`.

---

## How the frontend talks to API Gateway

- **URL:** `{API_BASE_URL}/moderate`
- **Method:** `POST`
- **Headers:** `Content-Type: application/json`
- **Body:**

  ```json
  {
    "imageBase64": "<base64 or data URL without prefix>",
    "contentType": "image/jpeg"
  }
  ```

- **Success response (example):**

  ```json
  {
    "imageId": "uuid",
    "status": "Approved",
    "s3Key": "uploads/uuid.jpg",
    "moderationLabels": [],
    "message": "Image passed moderation checks."
  }
  ```

If CORS fails, confirm API Gateway CORS / OPTIONS and that Lambda returns `Access-Control-Allow-Origin` (already set in `handler.py`).

---

## Testing and live demonstration

1. Deploy stack or attach API to Lambda as above.
2. Start static server for `frontend/`, set `API_BASE_URL`.
3. Upload a **benign** image (landscape, logo, screenshot of text) → expect **Approved** and empty or low-risk labels.
4. Upload content that violates your school/work policy **only where allowed**—Rekognition may return labels such as `Explicit Nudity`, `Violence`, etc. → **Rejected** with labels in the UI and in DynamoDB.
5. Show **DynamoDB → Explore items** for the latest `imageId`.
6. Show **S3 → uploads/** for stored objects.
7. Show **CloudWatch → Log groups → /aws/lambda/...** for request logs.

---

## Example test images and expected output

| Scenario | Example input | Expected `status` | Notes |
|----------|----------------|-------------------|--------|
| Safe | Nature/landscape JPEG from a free stock site | `Approved` | Often **no** moderation labels |
| Safe | Team photo in business attire | `Approved` | Usually clean or very low confidence |
| Flagged | Content with strong violence or adult themes (use only in permitted environments) | `Rejected` | `moderationLabels` lists categories and confidence % |
| Edge | Swimwear / sports imagery | Varies | May return labels; `STRICT_MODE=true` rejects if any label clears `MIN_CONFIDENCE` |

**Note:** Do not use illegal or harmful material for testing. For a classroom, coordinate with your instructor and use only appropriate sample images.

---

## Optional: pure S3-trigger pipeline

For a “upload only to S3” story, you can add **S3 Event Notifications** → second Lambda that reads the object and calls Rekognition, then writes DynamoDB. The browser would not get a direct synchronous response unless you add polling—document that tradeoff in your presentation.

---

## Troubleshooting

| Symptom | Fix |
|---------|-----|
| `413` / payload too large | Shrink image; stay under ~6 MB JSON |
| CORS error in browser | Deploy CORS on API Gateway; check OPTIONS |
| `AccessDenied` on S3 | Bucket name in env; IAM `s3:PutObject` on `uploads/*` |
| `AccessDenied` on Rekognition | IAM `rekognition:DetectModerationLabels` |
| DynamoDB errors | Table name env var; `PutItem` permission |
| Empty labels but rejected | Lower `MIN_CONFIDENCE` or set `STRICT_MODE=false` and retest |

---

## AWS student / Educate accounts

- Use a **single region**; avoid cross-region charges.
- Stay within **Free Tier** where possible (Lambda, API Gateway, DynamoDB on-demand often have free quotas; Rekognition may not).
- If a service is disabled, ask your admin or use a personal account for the demo.
- **Do not** commit access keys; use environment/IAM roles only.

---

## License

Demo code for education and presentations; use at your own risk. Amazon Rekognition results are probabilistic—not a sole basis for legal or employment decisions.
