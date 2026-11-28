import { HttpClient, HttpParams } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';
import { API_URL } from '../api.config';

export type CouponTipo = 'PORCENTAJE' | 'VALOR';
export type CouponEstado = 'Vigente' | 'Programado' | 'Vencido' | 'Agotado' | 'Inactivo';

export interface AdminCoupon {
  id: number;
  codigo: string;
  tipo: CouponTipo;
  tipo_display: string;
  valor: number;
  valido_desde: string;
  valido_hasta: string;
  usos_maximos: number;
  usos_actuales: number;
  activo: boolean;
  estado: CouponEstado;
}

export interface AdminCouponPayload {
  codigo: string;
  tipo: CouponTipo;
  valor: number;
  valido_desde: string;
  valido_hasta: string;
  /** null = 100 (valor por defecto del backend). */
  usos_maximos: number | null;
  activo: boolean;
}

@Injectable({ providedIn: 'root' })
export class AdminCouponsService {
  private readonly http = inject(HttpClient);
  private readonly baseUrl = `${API_URL}/admin/coupons`;

  getCoupons(search = ''): Observable<AdminCoupon[]> {
    let params = new HttpParams();
    if (search.trim()) params = params.set('search', search.trim());
    return this.http.get<AdminCoupon[]>(`${this.baseUrl}/`, { params });
  }

  getCoupon(id: number): Observable<AdminCoupon> {
    return this.http.get<AdminCoupon>(`${this.baseUrl}/${id}/`);
  }

  createCoupon(payload: AdminCouponPayload): Observable<AdminCoupon> {
    return this.http.post<AdminCoupon>(`${this.baseUrl}/`, payload);
  }

  updateCoupon(id: number, payload: Partial<AdminCouponPayload>): Observable<AdminCoupon> {
    return this.http.patch<AdminCoupon>(`${this.baseUrl}/${id}/`, payload);
  }

  /** No se borran cupones: se activan o desactivan. */
  setActivo(id: number, activo: boolean): Observable<AdminCoupon> {
    return this.http.patch<AdminCoupon>(`${this.baseUrl}/${id}/`, { activo });
  }
}
