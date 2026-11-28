import { CurrencyPipe } from '@angular/common';
import { Component, DestroyRef, OnInit, computed, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { FormsModule } from '@angular/forms';
import { ActivatedRoute, Router, RouterLink } from '@angular/router';
import { Subscription } from 'rxjs';
import { API_URL } from '../../../core/api.config';
import { AuthService } from '../../../core/services/auth.service';
import {
  CatalogService,
  Category,
  Product,
  SeccionParam,
  SizeOption,
} from '../../../core/services/catalog.service';
import { CartService } from '../../../core/services/cart.service';

const API_ORIGIN = API_URL.replace(/\/api\/v1\/?$/, '');
const SECCIONES_VALIDAS: readonly SeccionParam[] = ['mujer', 'hombre', 'ninos'];

interface ColorOption {
  name: string;
  hex: string;
  borderClass: string;
}

@Component({
  selector: 'app-catalog',
  imports: [RouterLink, FormsModule, CurrencyPipe],
  templateUrl: './catalog.component.html',
})
export class CatalogComponent implements OnInit {
  readonly auth = inject(AuthService);
  private readonly catalogService = inject(CatalogService);
  private readonly route = inject(ActivatedRoute);
  private readonly router = inject(Router);
  private readonly destroyRef = inject(DestroyRef);
  /** Petición de productos en curso: se cancela si llega otra (solo vale la última). */
  private productsRequest?: Subscription;

  /** Sección de la barra superior, leída del query param ?seccion= (sobrevive a recargar). */
  readonly selectedSection = signal<SeccionParam | ''>('');
  readonly secciones: { value: SeccionParam; label: string }[] = [
    { value: 'mujer', label: 'Mujer' },
    { value: 'hombre', label: 'Hombre' },
    { value: 'ninos', label: 'Niños' },
  ];

  /** Filtros de talla/color usados en la última carga (para calcular "Stock: N"). */
  private readonly appliedSize = signal<SizeOption | ''>('');
  private readonly appliedColor = signal<string>('');

  /** Productos cuya imagen no cargó: se muestra el marcador CLICKMODA. */
  readonly brokenImages = signal<ReadonlySet<number>>(new Set());

  readonly categories = signal<Category[]>([]);
  readonly products = signal<Product[]>([]);
  readonly totalCount = signal(0);
  readonly loading = signal(false);
  /** true tras la primera respuesta: desde entonces no se muestran las casillas de carga. */
  readonly loadedOnce = signal(false);
  readonly mobileFiltersOpen = signal(false);
  private readonly cartService = inject(CartService);
  readonly cartCount = this.cartService.totalUnits; // Valor visual del prototipo hasta conectar Carrito en Días 8-10


  // Estado de filtros
  readonly selectedCategories = signal<string[]>([]);
  readonly selectedSize = signal<SizeOption | ''>('');
  readonly selectedColor = signal<string>('');
  minPrice: number | null = null;
  maxPrice: number | null = null;
  searchText = '';
  ordering = '-creado_en';

  // Paginación (8 prendas por página como en el prototipo)
  readonly pageSize = 8;
  readonly currentPage = signal(1);
  readonly totalPages = computed(() =>
    Math.max(1, Math.ceil(this.totalCount() / this.pageSize))
  );
  readonly pageNumbers = computed(() =>
    Array.from({ length: this.totalPages() }, (_, i) => i + 1)
  );

  readonly sizes: SizeOption[] = ['XS', 'S', 'M', 'L', 'XL'];
  readonly colors: ColorOption[] = [
    { name: 'Negro', hex: '#111827', borderClass: 'border-gray-700' },
    { name: 'Azul', hex: '#1D4ED8', borderClass: 'border-blue-800' },
    { name: 'Ámbar', hex: '#F59E0B', borderClass: 'border-amber-600' },
    { name: 'Blanco', hex: '#FFFFFF', borderClass: 'border-gray-400' },
  ];

  ngOnInit(): void {
    this.cartService.loadCart().subscribe();
    this.catalogService.getCategories().subscribe({
      next: (cats) => this.categories.set(cats),
    });
    // La primera emisión hace la carga inicial; cada cambio de ?seccion= recarga desde la página 1.
    this.route.queryParamMap.pipe(takeUntilDestroyed(this.destroyRef)).subscribe((params) => {
      const raw = (params.get('seccion') ?? '').toLowerCase() as SeccionParam;
      this.selectedSection.set(SECCIONES_VALIDAS.includes(raw) ? raw : '');
      this.currentPage.set(1);
      this.loadProducts();
    });
  }

  toggleCategory(slug: string): void {
    const current = this.selectedCategories();
    if (current.includes(slug)) {
      this.selectedCategories.set(current.filter((item) => item !== slug));
    } else {
      this.selectedCategories.set([...current, slug]);
    }
  }

  toggleSize(size: SizeOption): void {
    this.selectedSize.set(this.selectedSize() === size ? '' : size);
  }

  toggleColor(colorName: string): void {
    this.selectedColor.set(this.selectedColor() === colorName ? '' : colorName);
  }

  applyFilters(): void {
    this.currentPage.set(1);
    this.loadProducts();
  }

  onOrderingChange(): void {
    this.currentPage.set(1);
    this.loadProducts();
  }

  quickFilterSearch(term: string): void {
    this.searchText = term;
    this.applyFilters();
  }

  quickOrdering(order: string): void {
    this.ordering = order;
    this.applyFilters();
  }

  /** "Limpiar" de la barra lateral: reinicia filtros, búsqueda y orden, pero CONSERVA la sección. */
  clearFilters(): void {
    this.resetFiltros();
    this.loadProducts();
  }

  /**
   * "Ver todo el catálogo" y logo: vuelve a "/" sin ningún query param (sin sección,
   * búsqueda, filtros ni orden de "Ofertas") y recarga la lista completa.
   */
  verTodoElCatalogo(event?: Event): void {
    event?.preventDefault();
    this.resetFiltros();
    this.selectedSection.set('');
    if (this.route.snapshot.queryParamMap.keys.length > 0) {
      // La suscripción a queryParamMap hace la carga al cambiar la URL.
      void this.router.navigate(['/']);
    } else {
      // Ya estamos en "/": la navegación no emitiría nada, se recarga directamente.
      this.loadProducts();
    }
  }

  private resetFiltros(): void {
    this.selectedCategories.set([]);
    this.selectedSize.set('');
    this.selectedColor.set('');
    this.minPrice = null;
    this.maxPrice = null;
    this.searchText = '';
    this.ordering = '-creado_en';
    this.currentPage.set(1);
  }

  goToPage(page: number): void {
    if (page < 1 || page > this.totalPages()) return;
    this.currentPage.set(page);
    this.loadProducts();
  }

  loadProducts(): void {
    this.loading.set(true);
    this.appliedSize.set(this.selectedSize());
    this.appliedColor.set(this.selectedColor());
    this.productsRequest?.unsubscribe();
    this.productsRequest = this.catalogService
      .getProducts({
        seccion: this.selectedSection(),
        categories: this.selectedCategories(),
        size: this.selectedSize(),
        color: this.selectedColor(),
        min_price: this.minPrice,
        max_price: this.maxPrice,
        search: this.searchText,
        ordering: this.ordering,
        page: this.currentPage(),
      })
      .subscribe({
        next: (res) => {
          this.products.set(res.results);
          this.totalCount.set(res.count);
          this.loading.set(false);
          this.loadedOnce.set(true);
        },
        error: () => {
          this.loading.set(false);
          this.loadedOnce.set(true);
        },
      });
  }

  /** URL de la primera imagen, o null si no existe / no es válida (se muestra "CLICKMODA"). */
  getProductPreviewImage(product: Product): string | null {
    if (this.brokenImages().has(product.id)) return null;
    const firstImg = product.imagenes?.[0]?.url?.trim();
    if (!firstImg) return null;
    if (firstImg.startsWith('/media/')) {
      return `${API_ORIGIN}${firstImg}`;
    }
    if (
      firstImg.startsWith('http://') ||
      firstImg.startsWith('https://') ||
      firstImg.startsWith('data:')
    ) {
      return firstImg;
    }
    return null;
  }

  markImageBroken(productId: number): void {
    this.brokenImages.update((prev) => new Set(prev).add(productId));
  }

  /**
   * Stock que muestra la tarjeta: suma de las variantes visibles según los filtros de
   * talla/color aplicados; sin esos filtros, el stock total del producto.
   */
  stockVisible(product: Product): number {
    const size = this.appliedSize();
    const color = this.appliedColor().trim().toLowerCase();
    if (!size && !color) return product.stock_total;
    return product.variantes
      .filter(
        (v) => (!size || v.talla === size) && (!color || v.color.trim().toLowerCase() === color),
      )
      .reduce((acc, v) => acc + v.stock, 0);
  }

  formatSizesLabel(sizes: SizeOption[]): string {
    if (!sizes || sizes.length === 0) return 'Sin stock';
    if (sizes.length === 1) return `Talla ${sizes[0]}`;
    return `Tallas ${sizes[0]} - ${sizes[sizes.length - 1]}`;
  }

  addToCartPreview(product: Product): void {
    const sizeFilter = this.selectedSize();
    const colorFilter = this.selectedColor();
    const variant =
      product.variantes.find(
        (v) =>
          v.stock > 0 &&
          (!sizeFilter || v.talla === sizeFilter) &&
          (!colorFilter || v.color === colorFilter)
      ) ?? product.variantes.find((v) => v.stock > 0);
    if (!variant) return;
    this.cartService.addItem(variant.id, 1).subscribe();
  }
}