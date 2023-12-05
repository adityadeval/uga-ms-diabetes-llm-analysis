import { ComponentFixture, TestBed } from '@angular/core/testing';
import { utils, write } from 'xlsx';

import { ExcelDisplayComponent } from './excel-display.component';

function workbookBytes(rows: unknown[][]): ArrayBuffer {
  const workbook = utils.book_new();
  utils.book_append_sheet(workbook, utils.aoa_to_sheet(rows), 'Sheet1');
  return write(workbook, { type: 'array', bookType: 'xlsx' });
}

describe('ExcelDisplayComponent', () => {
  let component: ExcelDisplayComponent;
  let fixture: ComponentFixture<ExcelDisplayComponent>;
  let element: HTMLElement;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [ExcelDisplayComponent],
    }).compileComponents();

    fixture = TestBed.createComponent(ExcelDisplayComponent);
    component = fixture.componentInstance;
    element = fixture.nativeElement;
    fixture.detectChanges();
  });

  it('shows no table before a file is given', () => {
    expect(element.querySelector('table')).toBeNull();
  });

  it('shows the first row as headers and the other rows as cells', () => {
    component.showWorkbook(
      workbookBytes([
        ['Patient Name', 'Age', 'Sugar Level'],
        ['Alex', 22, 199],
        ['Sarah', 28, 198],
      ]),
    );
    fixture.detectChanges();

    const headers = Array.from(element.querySelectorAll('th')).map((th) => th.textContent);
    const cells = Array.from(element.querySelectorAll('tbody tr')).map((tr) =>
      Array.from(tr.querySelectorAll('td')).map((td) => td.textContent),
    );
    expect(headers).toEqual(['Patient Name', 'Age', 'Sugar Level']);
    expect(cells).toEqual([
      ['Alex', '22', '199'],
      ['Sarah', '28', '198'],
    ]);
  });

  it('keeps empty cells in place', () => {
    component.showWorkbook(workbookBytes([['Title', 'Year', 'Prevention'], ['Report', '', 'Exercise']]));

    expect(component.excelData).toEqual([['Report', '', 'Exercise']]);
  });

  it('reports a file that is not a workbook', () => {
    component.showWorkbook(new Uint8Array([80, 75, 3, 4, 0, 0]).buffer);
    fixture.detectChanges();

    expect(component.headers).toEqual([]);
    expect(element.querySelector('.error')?.textContent).toContain('could not be read');
  });
});
