import { CommonModule } from '@angular/common';
import { Component, OnInit } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Observable } from 'rxjs';

import { ApiService, Report, Source, TableResult, errorMessage } from './api.service';
import { ExcelDisplayComponent } from './excel-display/excel-display.component';

type Mode = 'question' | 'reports' | 'patients';

/** One result table on the page: the Excel file the backend wrote and the state of the request. */
interface TablePanel {
  busy: boolean;
  error: string;
  fileName: string;
  file: Blob | null;
}

const newPanel = (): TablePanel => ({ busy: false, error: '', fileName: '', file: null });

@Component({
  selector: 'app-root',
  standalone: true,
  imports: [CommonModule, FormsModule, ExcelDisplayComponent],
  templateUrl: './app.component.html',
  styleUrl: './app.component.css',
})
export class AppComponent implements OnInit {
  title = 'Diabetes Analysis Tool';
  mode: Mode = 'question';

  // Reports
  reports: Report[] = [];
  selectedFiles: File[] = [];
  dragging = false;
  uploading = false;
  uploadError = '';
  apiKeyMissing = false;

  // Free question
  question = '';
  answer = '';
  sources: string[] = [];
  asking = false;
  askError = '';

  // Use case 1: attributes of every report
  attributes = [
    { value: 'Coexisting Conditions and Complications' },
    { value: 'Risk Factors' },
    { value: 'Prevention' },
  ];
  reportTable = newPanel();

  // Use case 2: recommendations for patients
  narratives = '';
  narrativeFile: File | null = null;
  patientTable = newPanel();

  constructor(private api: ApiService) {}

  ngOnInit(): void {
    this.api.health().subscribe({
      next: (health) => (this.apiKeyMissing = !health.api_key_set),
      error: (error) => (this.uploadError = errorMessage(error)),
    });
    this.api.listReports().subscribe({
      next: (response) => (this.reports = response.reports),
      error: () => undefined, // the health call already reports an unreachable backend
    });
  }

  // ---------------------------------------------------------------- reports

  onDragOver(event: DragEvent): void {
    event.preventDefault();
    this.dragging = true;
  }

  onDrop(event: DragEvent): void {
    event.preventDefault();
    this.dragging = false;
    this.selectFiles(Array.from(event.dataTransfer?.files ?? []));
  }

  onFilesPicked(input: HTMLInputElement): void {
    this.selectFiles(Array.from(input.files ?? []));
    input.value = ''; // so that picking the same file again fires the event
  }

  selectFiles(files: File[]): void {
    const pdfs = files.filter((file) => file.name.toLowerCase().endsWith('.pdf'));
    this.uploadError = pdfs.length < files.length ? 'Reports are uploaded as PDF files.' : '';
    for (const pdf of pdfs) {
      if (!this.selectedFiles.some((file) => file.name === pdf.name)) {
        this.selectedFiles.push(pdf);
      }
    }
  }

  /** Uploads the selected files; with nothing selected the button opens the file chooser. */
  upload(picker: HTMLInputElement): void {
    if (this.selectedFiles.length === 0) {
      picker.click();
      return;
    }
    this.uploading = true;
    this.uploadError = '';
    this.api.uploadReports(this.selectedFiles).subscribe({
      next: (response) => {
        this.reports = response.reports;
        this.selectedFiles = [];
        this.uploading = false;
      },
      error: (error) => {
        this.uploadError = errorMessage(error);
        this.uploading = false;
      },
    });
  }

  removeAllReports(): void {
    this.api.clearReports().subscribe({
      next: (response) => {
        this.reports = response.reports;
        this.answer = '';
        this.sources = [];
        this.reportTable = newPanel();
        this.patientTable = newPanel();
      },
      error: (error) => (this.uploadError = errorMessage(error)),
    });
  }

  // ---------------------------------------------------------------- free question

  submitQuestion(): void {
    if (!this.question.trim() || this.asking) {
      return;
    }
    this.asking = true;
    this.askError = '';
    this.answer = '';
    this.sources = [];
    this.api.ask(this.question.trim()).subscribe({
      next: (response) => {
        this.answer = response.answer;
        this.sources = describeSources(response.sources);
        this.asking = false;
      },
      error: (error) => {
        this.askError = errorMessage(error);
        this.asking = false;
      },
    });
  }

  // ---------------------------------------------------------------- use case 1

  addAttribute(afterIndex: number): void {
    this.attributes.splice(afterIndex + 1, 0, { value: '' });
  }

  removeAttribute(index: number): void {
    this.attributes.splice(index, 1);
  }

  get enteredAttributes(): string[] {
    return this.attributes.map((attribute) => attribute.value.trim()).filter((value) => value);
  }

  fetchDetails(): void {
    this.runTable(this.reportTable, this.api.analyzeReports(this.enteredAttributes));
  }

  // ---------------------------------------------------------------- use case 2

  onNarrativeFilePicked(input: HTMLInputElement): void {
    this.narrativeFile = input.files?.[0] ?? null;
    input.value = '';
  }

  getRecommendations(): void {
    const request = this.narrativeFile
      ? this.api.recommendFromFile(this.narrativeFile)
      : this.api.recommendFromText(this.narratives);
    this.runTable(this.patientTable, request);
  }

  // ---------------------------------------------------------------- result tables

  /** Runs an analysis, then fetches the Excel file it produced so the page can show and save it. */
  private runTable(panel: TablePanel, request: Observable<TableResult>): void {
    if (panel.busy) {
      return;
    }
    panel.busy = true;
    panel.error = '';
    panel.file = null;

    const failed = (error: unknown) => {
      panel.error = errorMessage(error);
      panel.busy = false;
    };

    request.subscribe({
      next: (result) => {
        this.api.download(result.download).subscribe({
          next: (file) => {
            panel.file = file;
            panel.fileName = result.file;
            panel.busy = false;
          },
          error: failed,
        });
      },
      error: failed,
    });
  }

  save(panel: TablePanel): void {
    if (!panel.file) {
      return;
    }
    const url = URL.createObjectURL(panel.file);
    const link = document.createElement('a');
    link.href = url;
    link.download = panel.fileName;
    link.click();
    URL.revokeObjectURL(url);
  }
}

/** "Report 2020.pdf (pages 2, 5)" for every report that was used. */
export function describeSources(sources: Source[]): string[] {
  const pagesByFile = new Map<string, number[]>();
  for (const source of sources) {
    const pages = pagesByFile.get(source.file) ?? [];
    if (!pages.includes(source.page)) {
      pages.push(source.page);
    }
    pagesByFile.set(source.file, pages);
  }
  return Array.from(pagesByFile.entries()).map(([file, pages]) => {
    pages.sort((a, b) => a - b);
    return `${file} (${pages.length === 1 ? 'page' : 'pages'} ${pages.join(', ')})`;
  });
}
