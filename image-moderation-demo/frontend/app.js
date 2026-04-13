(function () {
  const fileInput = document.getElementById("file");
  const fileName = document.getElementById("file-name");
  const uploadBtn = document.getElementById("upload");
  const resultEl = document.getElementById("result");
  const rawEl = document.getElementById("raw");

  let selectedFile = null;

  fileInput.addEventListener("change", () => {
    selectedFile = fileInput.files && fileInput.files[0];
    fileName.textContent = selectedFile ? selectedFile.name : "";
    uploadBtn.disabled = !selectedFile;
    hideResult();
  });

  uploadBtn.addEventListener("click", async () => {
    if (!selectedFile) return;

    const base = window.API_BASE_URL;
    if (!base || base.includes("YOUR_API_ID")) {
      showError("Set window.API_BASE_URL in config.js to your API Gateway URL.");
      return;
    }

    uploadBtn.disabled = true;
    hideResult();

    try {
      const { base64, contentType } = await fileToBase64(selectedFile);
      const url = base.replace(/\/$/, "") + "/moderate";

      const res = await fetch(url, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          imageBase64: base64,
          contentType: contentType || selectedFile.type || "image/jpeg",
        }),
      });

      const data = await res.json().catch(() => ({}));

      if (!res.ok) {
        showError(data.error || data.detail || "Request failed (" + res.status + ")");
        rawEl.textContent = JSON.stringify(data, null, 2);
        rawEl.classList.remove("hidden");
        return;
      }

      if (data.status === "Approved") {
        showApproved(data);
      } else if (data.status === "Rejected") {
        showRejected(data);
      } else {
        showError("Unexpected response");
        rawEl.textContent = JSON.stringify(data, null, 2);
        rawEl.classList.remove("hidden");
      }
    } catch (e) {
      showError(e.message || String(e));
    } finally {
      uploadBtn.disabled = false;
    }
  });

  function fileToBase64(file) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => {
        const dataUrl = reader.result;
        const comma = dataUrl.indexOf(",");
        const base64 = comma >= 0 ? dataUrl.slice(comma + 1) : dataUrl;
        resolve({ base64, contentType: file.type });
      };
      reader.onerror = () => reject(new Error("Could not read file"));
      reader.readAsDataURL(file);
    });
  }

  function hideResult() {
    resultEl.className = "result hidden";
    resultEl.textContent = "";
    rawEl.classList.add("hidden");
    rawEl.textContent = "";
  }

  function showApproved(data) {
    resultEl.className = "result approved";
    resultEl.innerHTML =
      "Approved — image is allowed." +
      labelHtml(data.moderationLabels);
    rawEl.textContent = JSON.stringify(data, null, 2);
    rawEl.classList.remove("hidden");
  }

  function showRejected(data) {
    resultEl.className = "result rejected";
    resultEl.innerHTML =
      "Rejected — unsafe content detected." +
      labelHtml(data.moderationLabels);
    rawEl.textContent = JSON.stringify(data, null, 2);
    rawEl.classList.remove("hidden");
  }

  function showError(msg) {
    resultEl.className = "result error";
    resultEl.textContent = msg;
  }

  function escapeHtml(s) {
    const d = document.createElement("div");
    d.textContent = s;
    return d.innerHTML;
  }

  function labelHtml(labels) {
    if (!labels || !labels.length) {
      return '<p class="labels">No moderation labels above confidence threshold.</p>';
    }
    const lines = labels
      .map((l) =>
        escapeHtml(
          (l.Name || "?") +
            (l.ParentName ? " (" + l.ParentName + ")" : "") +
            " — " +
            (l.Confidence != null ? l.Confidence + "%" : "")
        )
      )
      .join("<br>");
    return '<p class="labels">' + lines + "</p>";
  }
})();
