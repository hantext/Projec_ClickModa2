import { Component, signal } from '@angular/core';
import { ComponentFixture, TestBed } from '@angular/core/testing';
import { Router, provideRouter } from '@angular/router';
import { Observable, Subject, of } from 'rxjs';
import { AuthService } from '../../../core/services/auth.service';
import { CartService } from '../../../core/services/cart.service';
import {
  CatalogFilters,
  CatalogService,
  PaginatedResponse,
  Product,
} from '../../../core/services/catalog.service';
import { CatalogComponent } from './catalog.component';

@Component({ template: '' })
class DummyComponent {}

/** CatalogService falso: registra los filtros y responde cuando el test lo decide. */
class FakeCatalogService {
  calls: CatalogFilters[] = [];
  pending: Subject<PaginatedResponse<Product>>[] = [];

  getCategories() {
    return of([]);
  }

  getProducts(filters: CatalogFilters): Observable<PaginatedResponse<Product>> {
    this.calls.push(filters);
    const subject = new Subject<PaginatedResponse<Product>>();
    this.pending.push(subject);
    return subject.asObservable();
  }

  /** Responde la última petición pendiente. */
  respond(count: number): void {
    const subject = this.pending[this.pending.length - 1];
    subject.next({ count, next: null, previous: null, results: [] });
    subject.complete();
  }

  get last(): CatalogFilters {
    return this.calls[this.calls.length - 1];
  }
}

describe('CatalogComponent: "Ver todo el catálogo"', () => {
  let fixture: ComponentFixture<CatalogComponent>;
  let catalog: FakeCatalogService;
  let router: Router;

  const q = (testId: string) =>
    (fixture.nativeElement as HTMLElement).querySelector<HTMLElement>(`[data-testid="${testId}"]`);

  beforeEach(async () => {
    catalog = new FakeCatalogService();
    await TestBed.configureTestingModule({
      imports: [CatalogComponent],
      providers: [
        provideRouter([
          { path: '', component: DummyComponent },
          { path: '**', component: DummyComponent },
        ]),
        { provide: CatalogService, useValue: catalog },
        {
          provide: CartService,
          useValue: { loadCart: () => of(null), totalUnits: signal(0), addItem: () => of(null) },
        },
        {
          provide: AuthService,
          useValue: { isLoggedIn: () => false, isAdmin: () => false },
        },
      ],
    }).compileComponents();

    router = TestBed.inject(Router);
    await router.navigateByUrl('/?seccion=ninos');
    fixture = TestBed.createComponent(CatalogComponent);
    fixture.detectChanges();
    await fixture.whenStable();

    // Sección Niños sin productos -> estado vacío
    expect(catalog.last.seccion).toBe('ninos');
    catalog.respond(0);
    fixture.detectChanges();
    expect(q('catalog-empty')).not.toBeNull();
  });

  it('navega a "/" sin query params y recarga sin sección, búsqueda, filtros ni orden', async () => {
    const component = fixture.componentInstance;
    component.searchText = 'zzz';
    component.ordering = 'precio_base'; // "Ofertas"
    component.selectedSize.set('M');

    q('ver-todo')!.click();
    await fixture.whenStable();
    fixture.detectChanges();

    expect(router.url).toBe('/');
    expect(catalog.last.seccion).toBe('');
    expect(catalog.last.search).toBe('');
    expect(catalog.last.size).toBe('');
    expect(catalog.last.categories).toEqual([]);
    expect(catalog.last.ordering).toBe('-creado_en');
    expect(component.selectedSection()).toBe('');

    // Mientras carga no aparecen las casillas vacías
    expect(q('catalog-skeleton')).toBeNull();

    catalog.respond(3);
    fixture.detectChanges();
    expect(component.totalCount()).toBe(3);
  });

  it('"Limpiar" de la barra lateral conserva la sección', async () => {
    q('limpiar-filtros')!.click();
    await fixture.whenStable();

    expect(router.url).toBe('/?seccion=ninos');
    expect(catalog.last.seccion).toBe('ninos');
  });

  it('ya en "/" (vacío por búsqueda) recarga directamente sin navegar', async () => {
    await router.navigateByUrl('/');
    await fixture.whenStable();
    catalog.respond(0);
    fixture.componentInstance.searchText = 'zzz';
    const before = catalog.calls.length;

    fixture.componentInstance.verTodoElCatalogo();

    expect(catalog.calls.length).toBe(before + 1);
    expect(catalog.last.search).toBe('');
    expect(router.url).toBe('/');
  });
});
