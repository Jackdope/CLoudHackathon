import { Component } from '@angular/core';

interface UploadedFile {
  name: string;
  type: string;
  size: string;
  date: Date;
}

@Component({
  selector: 'app-root',
  templateUrl: './app.component.html',
  styleUrls: ['./app.component.css']
})
export class AppComponent {
  // 1. Data Binding: Title and Status
  projectTitle = 'Angular File Manager';
  isListView = true;

  // 2. Data for *ngFor (Structural Directive)
  files: UploadedFile[] = [
    { name: 'resume.pdf', type: 'PDF', size: '1.2 MB', date: new Date() },
    { name: 'styles.css', type: 'CSS', size: '15 KB', date: new Date() }
  ];

  // 3. Method to simulate file upload
  addFile() {
    const newFile: UploadedFile = {
      name: `new_upload_${this.files.length + 1}.txt`,
      type: 'TXT',
      size: '2 KB',
      date: new Date()
    };
    this.files.push(newFile);
  }

  // 4. Method to toggle UI view
  toggleView() {
    this.isListView = !this.isListView;
  }
}