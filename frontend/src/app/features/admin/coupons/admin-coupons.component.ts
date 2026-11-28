import { CurrencyPipe, DatePipe } from '@angular/common';
import { HttpErrorResponse } from '@angular/common/http';
import {
  Component,
  DestroyRef,
  ElementRef,
  OnInit,
  inject,
  signal,
  viewChild,
} from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import {
  AbstractControl,
  NonNullableFormBuilder,
  ReactiveFormsModule,
  ValidationErrors,
  Validators,
} from '@angular/forms';
import {
  AdminCoupon,
  AdminCouponPayload,
  AdminCouponsService,
  CouponEstado,
  CouponTipo,
} from '../../../core/services/admin-coupons.service';

/** Fecha ISO -> valor de <input type="datetime-local"> en la hora local del navegador. */
function isoToLocalInput(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '';
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

/** Valor de datetime-local (hora local) -> ISO con zona horaria. */
function localInputToIso(value: string): string {
  return new Date(value).toISOString();
}

function rangoFechasValidator(group: AbstractControl): ValidationErrors | null {
  const desde = group.get('valido_desde')?.value as string;
  const hasta = group.get('valido_hasta')?.value as string;
  if (!desde || !hasta) return null;
  return new Date(hasta).getTime() > new Date(desde).getTime() ? null : { rangoFechas: true };
}

function porcentajeMaximoValidator(group: AbstractControl): ValidationErrors | null {
  const tipo = group.get('tipo')?.value as CouponTipo;
  const valor = Number(group.get('valor')?.value);
  return tipo === 'PORCENTAJE' && valor > 100 ? { porcentajeMaximo: true } : null;
}

@Component({
  selector: 'app-admin-coupons',
  imports: [ReactiveFormsModule, CurrencyPipe, DatePipe],
  templateUrl: './admin-coupons.component.html',
  styleUrl: './admin-coupons.component.css',
})
export class AdminCouponsComponent implements OnInit {
  private readonly couponsService = inject(AdminCouponsService);
  private readonly fb = inject(NonNullableFormBuilder);
  private readonly destroyRef = inject(DestroyRef);
  private readonly formRef = viewChild<ElementRef<HTMLFormElement>>('couponFormEl');

  readonly coupons = signal<AdminCoupon[]>([]);
  readonly loading = signal(false);
  readonly saving = signal(false);
  readonly submitted = signal(false);
  readonly editingId = signal<number | null>(null);
  readonly togglingId = signal<number | null>(null);

  /** Resultado del guardado (junto a los botones del formulario). */
  readonly feedbackMessage = signal<string | null>(null);
  readonly saveError = signal<string | null>(null);
  /** Errores de carga o de activar/desactivar (arriba). */
  readonly errorMessage = signal<string | null>(null);
  readonly listMessage = signal<string | null>(null);

  readonly couponForm = this.fb.group(
    {
      codigo: ['', [Validators.required, Validators.maxLength(40), Validators.pattern(/^\S+$/)]],
      tipo: this.fb.control<CouponTipo>('PORCENTAJE', [Validators.required]),
      valor: this.fb.control<number | null>(null, [Validators.required, Validators.min(1)]),
      valido_desde: ['', [Validators.required]],
      valido_hasta: ['', [Validators.required]],
      usos_maximos: this.fb.control<number | null>(null, [Validators.min(1)]),
      activo: [true],
    },
    { validators: [rangoFechasValidator, porcentajeMaximoValidator] },
  );

  ngOnInit(): void {
    this.resetForm();
    this.loadCoupons();
    // Un "guardado" viejo no queda visible mientras hay cambios nuevos.
    this.couponForm.valueChanges
      .pipe(takeUntilDestroyed(this.destroyRef))
      .subscribe(() => this.feedbackMessage.set(null));
  }

  get tipoActual(): CouponTipo {
    return this.couponForm.controls.tipo.value;
  }

  loadCoupons(): void {
    this.loading.set(true);
    this.couponsService.getCoupons().subscribe({
      next: (list) => {
        this.coupons.set(list);
        this.loading.set(false);
      },
      error: (err: HttpErrorResponse) => {
        this.loading.set(false);
        this.errorMessage.set(err.error?.detail ?? 'No fue posible cargar los cupones.');
      },
    });
  }

  isFieldInvalid(
    name: 'codigo' | 'tipo' | 'valor' | 'valido_desde' | 'valido_hasta' | 'usos_maximos',
  ): boolean {
    const ctrl = this.couponForm.controls[name];
    return ctrl.invalid && (ctrl.touched || this.submitted());
  }

  showFormError(error: 'rangoFechas' | 'porcentajeMaximo'): boolean {
    return this.couponForm.hasError(error) && (this.submitted() || this.couponForm.touched);
  }

  startEdit(coupon: AdminCoupon): void {
    this.editingId.set(coupon.id);
    this.submitted.set(false);
    this.saveError.set(null);
    this.couponForm.reset(
      {
        codigo: coupon.codigo,
        tipo: coupon.tipo,
        valor: Number(coupon.valor),
        valido_desde: isoToLocalInput(coupon.valido_desde),
        valido_hasta: isoToLocalInput(coupon.valido_hasta),
        usos_maximos: coupon.usos_maximos,
        activo: coupon.activo,
      },
      { emitEvent: false },
    );
    this.feedbackMessage.set(null);
    this.formRef()?.nativeElement.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }

  cancelEdit(): void {
    this.editingId.set(null);
    this.submitted.set(false);
    this.saveError.set(null);
    this.resetForm();
  }

  submitCoupon(): void {
    this.submitted.set(true);
    this.feedbackMessage.set(null);
    this.saveError.set(null);

    if (this.couponForm.invalid) {
      this.couponForm.markAllAsTouched();
      this.focusFirstInvalid();
      return;
    }

    const raw = this.couponForm.getRawValue();
    const usos = raw.usos_maximos;
    const payload: AdminCouponPayload = {
      codigo: raw.codigo.trim().toUpperCase(),
      tipo: raw.tipo,
      valor: Number(raw.valor),
      valido_desde: localInputToIso(raw.valido_desde),
      valido_hasta: localInputToIso(raw.valido_hasta),
      usos_maximos: usos === null || String(usos) === '' ? null : Number(usos),
      activo: raw.activo,
    };

    const id = this.editingId();
    this.saving.set(true);
    const request$ =
      id !== null
        ? this.couponsService.updateCoupon(id, payload)
        : this.couponsService.createCoupon(payload);

    request$.subscribe({
      next: (saved) => {
        this.saving.set(false);
        this.upsertCoupon(saved);
        if (id === null) {
          this.resetForm();
        } else {
          this.startEdit(saved);
        }
        this.submitted.set(false);
        this.feedbackMessage.set(
          id !== null ? `Cupón ${saved.codigo} actualizado.` : `Cupón ${saved.codigo} creado.`,
        );
      },
      error: (err: HttpErrorResponse) => {
        this.saving.set(false);
        this.saveError.set(this.extractErrorMessage(err));
      },
    });
  }

  toggleActivo(coupon: AdminCoupon): void {
    if (this.togglingId() !== null) return;
    this.togglingId.set(coupon.id);
    this.errorMessage.set(null);
    this.listMessage.set(null);

    this.couponsService.setActivo(coupon.id, !coupon.activo).subscribe({
      next: (saved) => {
        this.togglingId.set(null);
        this.upsertCoupon(saved);
        this.listMessage.set(
          saved.activo ? `Cupón ${saved.codigo} activado.` : `Cupón ${saved.codigo} desactivado.`,
        );
        if (this.editingId() === saved.id) {
          this.couponForm.controls.activo.setValue(saved.activo, { emitEvent: false });
        }
      },
      error: (err: HttpErrorResponse) => {
        this.togglingId.set(null);
        this.errorMessage.set(this.extractErrorMessage(err));
      },
    });
  }

  estadoClass(estado: CouponEstado): string {
    return `badge badge--${estado.toLowerCase()}`;
  }

  private upsertCoupon(saved: AdminCoupon): void {
    const list = this.coupons();
    const idx = list.findIndex((c) => c.id === saved.id);
    this.coupons.set(
      idx >= 0 ? list.map((c) => (c.id === saved.id ? saved : c)) : [saved, ...list],
    );
  }

  private resetForm(): void {
    const ahora = new Date();
    const en30dias = new Date(ahora.getTime() + 30 * 24 * 60 * 60 * 1000);
    this.couponForm.reset(
      {
        codigo: '',
        tipo: 'PORCENTAJE',
        valor: null,
        valido_desde: isoToLocalInput(ahora.toISOString()),
        valido_hasta: isoToLocalInput(en30dias.toISOString()),
        usos_maximos: null,
        activo: true,
      },
      { emitEvent: false },
    );
  }

  private focusFirstInvalid(): void {
    const el = this.formRef()?.nativeElement.querySelector<HTMLElement>(
      '[aria-invalid="true"], .ng-invalid:not(form)',
    );
    el?.focus();
  }

  private extractErrorMessage(err: HttpErrorResponse): string {
    const body = err.error;
    if (!body) return 'No se pudo guardar el cupón.';
    if (typeof body.detail === 'string') return body.detail;
    for (const key of [
      'codigo',
      'tipo',
      'valor',
      'valido_desde',
      'valido_hasta',
      'usos_maximos',
      'activo',
      'non_field_errors',
    ]) {
      const val = body[key];
      if (Array.isArray(val) && val[0]) return String(val[0]);
      if (typeof val === 'string') return val;
    }
    return 'Verifica los datos del cupón e inténtalo de nuevo.';
  }
}
