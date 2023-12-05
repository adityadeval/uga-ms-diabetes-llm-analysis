import { HttpClient, HttpErrorResponse } from '@angular/common/http';
import { Injectable } from '@angular/core';
import { Observable } from 'rxjs';

/** One uploaded CDC report. */
export interface Report {
  file: string;
  pages: number;
  chunks: number;
}

/** A page of a report that was given to the model as context. */
export interface Source {
  file: string;
  page: number;
}

export interface Answer {
  answer: string;
  sources: Source[];
}

/** A result table and the Excel file the backend wrote for it. */
export interface TableResult {
  columns: string[];
  rows: string[][];
  file: string;
  download: string;
}

export interface Health {
  status: string;
  model: string;
  api_key_set: boolean;
}

/** Calls to the Flask backend. In development `ng serve` forwards /api to it (proxy.conf.json). */
@Injectable({ providedIn: 'root' })
export class ApiService {
  constructor(private http: HttpClient) {}

  health(): Observable<Health> {
    return this.http.get<Health>('/api/health');
  }

  listReports(): Observable<{ reports: Report[] }> {
    return this.http.get<{ reports: Report[] }>('/api/reports');
  }

  uploadReports(files: File[]): Observable<{ reports: Report[] }> {
    const form = new FormData();
    for (const file of files) {
      form.append('files', file, file.name);
    }
    return this.http.post<{ reports: Report[] }>('/api/reports', form);
  }

  clearReports(): Observable<{ reports: Report[] }> {
    return this.http.delete<{ reports: Report[] }>('/api/reports');
  }

  ask(question: string): Observable<Answer> {
    return this.http.post<Answer>('/api/ask', { question });
  }

  analyzeReports(attributes: string[]): Observable<TableResult> {
    return this.http.post<TableResult>('/api/analyze-reports', { attributes });
  }

  recommendFromText(text: string): Observable<TableResult> {
    return this.http.post<TableResult>('/api/recommendations', { text });
  }

  recommendFromFile(file: File): Observable<TableResult> {
    const form = new FormData();
    form.append('file', file, file.name);
    return this.http.post<TableResult>('/api/recommendations', form);
  }

  /** Fetches a generated Excel file. */
  download(path: string): Observable<Blob> {
    return this.http.get(path, { responseType: 'blob' });
  }
}

/** The message to show for a failed call: the backend's own message when it sent one. */
export function errorMessage(error: unknown): string {
  if (error instanceof HttpErrorResponse) {
    if (error.error && typeof error.error.error === 'string') {
      return error.error.error;
    }
    if (error.status === 0 || error.status === 504) {
      return 'The backend could not be reached. Start it with "flask --app app run" in the backend folder.';
    }
    return `The request failed (${error.status}).`;
  }
  return 'The request failed.';
}
