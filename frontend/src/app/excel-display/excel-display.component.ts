import { CommonModule } from '@angular/common';
import { Component, Input, OnChanges, SimpleChanges } from '@angular/core';
import { read, utils } from 'xlsx';

/** Shows the first sheet of an Excel file as a table: the first row as headers, the rest as rows. */
@Component({
  selector: 'app-excel-display',
  standalone: true,
  imports: [CommonModule],
  templateUrl: './excel-display.component.html',
  styleUrl: './excel-display.component.css',
})
export class ExcelDisplayComponent implements OnChanges {
  /** The Excel file to show. */
  @Input() file: Blob | null = null;

  headers: string[] = [];
  excelData: string[][] = [];
  error = '';

  ngOnChanges(changes: SimpleChanges): void {
    if (changes['file']) {
      if (this.file) {
        this.readExcel(this.file);
      } else {
        this.clear();
      }
    }
  }

  readExcel(file: Blob): void {
    const reader = new FileReader();
    reader.onload = () => this.showWorkbook(reader.result as ArrayBuffer);
    reader.onerror = () => {
      this.clear();
      this.error = 'The Excel file could not be read.';
    };
    reader.readAsArrayBuffer(file);
  }

  showWorkbook(data: ArrayBuffer): void {
    this.clear();
    try {
      const workbook = read(data, { type: 'array' });
      const worksheet = workbook.Sheets[workbook.SheetNames[0]];
      const rows = utils.sheet_to_json<unknown[]>(worksheet, { header: 1, defval: '' });
      if (rows.length === 0) {
        return;
      }
      this.headers = rows[0].map((cell) => String(cell));
      this.excelData = rows.slice(1).map((row) => row.map((cell) => String(cell)));
    } catch {
      this.error = 'The Excel file could not be read.';
    }
  }

  private clear(): void {
    this.headers = [];
    this.excelData = [];
    this.error = '';
  }
}
