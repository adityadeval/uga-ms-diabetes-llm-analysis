import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { ComponentFixture, TestBed } from '@angular/core/testing';

import { AppComponent, describeSources } from './app.component';

describe('AppComponent', () => {
  let fixture: ComponentFixture<AppComponent>;
  let app: AppComponent;
  let http: HttpTestingController;
  let element: HTMLElement;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [AppComponent],
      providers: [provideHttpClient(), provideHttpClientTesting()],
    }).compileComponents();

    fixture = TestBed.createComponent(AppComponent);
    app = fixture.componentInstance;
    element = fixture.nativeElement;
    http = TestBed.inject(HttpTestingController);

    fixture.detectChanges(); // ngOnInit
    http.expectOne('/api/health').flush({ status: 'ok', model: 'gpt-3.5-turbo', api_key_set: true });
    http.expectOne('/api/reports').flush({ reports: [{ file: 'Report 2020.pdf', pages: 32, chunks: 140 }] });
    fixture.detectChanges();
  });

  afterEach(() => http.verify());

  it('shows the banner and the uploaded reports', () => {
    expect(element.querySelector('h1')?.textContent).toContain('DIABETES ANALYSIS TOOL');
    expect(element.querySelector('.reports li')?.textContent).toContain('Report 2020.pdf (32 pages)');
  });

  it('accepts only PDF files for upload and sends them as form data', () => {
    const picker = document.createElement('input');
    app.selectFiles([new File(['x'], 'Report 2021.pdf'), new File(['x'], 'notes.txt')]);

    expect(app.selectedFiles.map((file) => file.name)).toEqual(['Report 2021.pdf']);
    expect(app.uploadError).toContain('PDF');

    app.upload(picker);
    const request = http.expectOne('/api/reports');
    expect(request.request.method).toBe('POST');
    expect((request.request.body as FormData).getAll('files').length).toBe(1);
    request.flush({ reports: [{ file: 'Report 2021.pdf', pages: 30, chunks: 120 }] });

    expect(app.selectedFiles).toEqual([]);
    expect(app.reports[0].file).toBe('Report 2021.pdf');
  });

  it('asks a question and shows the answer with its sources', () => {
    app.question = 'Which age group rose most?';
    app.submitQuestion();

    const request = http.expectOne('/api/ask');
    expect(request.request.body).toEqual({ question: 'Which age group rose most?' });
    request.flush({
      answer: 'The 45-64 age group.',
      sources: [
        { file: 'Report 2020.pdf', page: 5 },
        { file: 'Report 2020.pdf', page: 2 },
      ],
    });
    fixture.detectChanges();

    expect(app.answer).toBe('The 45-64 age group.');
    expect(element.querySelector('.sources')?.textContent).toContain('Report 2020.pdf (pages 2, 5)');
  });

  it('shows the message of the backend when a call fails', () => {
    app.question = 'Anything?';
    app.submitQuestion();
    http
      .expectOne('/api/ask')
      .flush({ error: 'Upload at least one report first.' }, { status: 400, statusText: 'Bad Request' });

    expect(app.askError).toBe('Upload at least one report first.');
    expect(app.asking).toBeFalse();
  });

  it('sends the entered attributes and loads the Excel file of the result', () => {
    app.attributes = [{ value: ' Risk Factors ' }, { value: '' }, { value: 'Prevention' }];
    app.fetchDetails();

    const request = http.expectOne('/api/analyze-reports');
    expect(request.request.body).toEqual({ attributes: ['Risk Factors', 'Prevention'] });
    request.flush({ columns: [], rows: [], file: 'cdc-reports-1.xlsx', download: '/api/downloads/cdc-reports-1.xlsx' });

    const blob = new Blob(['x']);
    http.expectOne('/api/downloads/cdc-reports-1.xlsx').flush(blob);

    expect(app.reportTable.file).toBe(blob);
    expect(app.reportTable.fileName).toBe('cdc-reports-1.xlsx');
    expect(app.reportTable.busy).toBeFalse();
  });

  it('sends patient narratives as text, or as a file when one is chosen', () => {
    app.narratives = "Patient 1\nI'm Alex.";
    app.getRecommendations();
    const asText = http.expectOne('/api/recommendations');
    expect(asText.request.body).toEqual({ text: "Patient 1\nI'm Alex." });
    asText.flush({ error: 'Upload at least one report first.' }, { status: 400, statusText: 'Bad Request' });
    expect(app.patientTable.error).toBe('Upload at least one report first.');

    app.narrativeFile = new File(['x'], 'patients.docx');
    app.getRecommendations();
    const asFile = http.expectOne('/api/recommendations');
    expect(asFile.request.body instanceof FormData).toBeTrue();
    asFile.flush({ error: 'x' }, { status: 400, statusText: 'Bad Request' });
  });
});

describe('describeSources', () => {
  it('groups pages by report and sorts them', () => {
    expect(
      describeSources([
        { file: 'B.pdf', page: 7 },
        { file: 'A.pdf', page: 3 },
        { file: 'B.pdf', page: 2 },
        { file: 'B.pdf', page: 7 },
      ]),
    ).toEqual(['B.pdf (pages 2, 7)', 'A.pdf (page 3)']);
  });
});
