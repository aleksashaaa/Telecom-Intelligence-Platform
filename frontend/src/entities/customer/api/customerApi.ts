import { useQuery } from "@tanstack/react-query";
import { apiClient } from "@/shared/api";

export interface Page<T> { items: T[]; total: number; limit: number; offset: number }
export interface Customer { customer_id: string; tenure_months: number; contract_type: string; status: string | null; risk_level: string | null; churn_probability: string | null }
export type CustomerSortField = "contract_type" | "tenure_months" | "risk_level" | "churn_probability";
export type SortDirection = "asc" | "desc";
export interface Prediction { model_version_id: string; churn_probability: string; risk_level: string; trigger_reason: string; predicted_at: string }
export interface CustomerDetail {
  profile: { customer_id: string; gender: string; senior_citizen: boolean; partner: boolean; dependents: boolean; tenure_months: number; internet_service_type: string; unlimited_data: boolean; paperless_billing: boolean };
  location: { city: string; state: string; country: string; zip_code: string };
  contract_type: string; payment_method: string;
  billing: { monthly_charge: string; total_charges: string | null; total_revenue: string } | null;
  status: { status: string; satisfaction_score: number | null; churn_category: string | null; churn_reason: string | null; cltv: string | null } | null;
  services: { service: { service_instance_id: string; monthly_price: string | null; ended_at: string | null }; product: { name: string; category: string } }[];
  prediction: Prediction | null;
}
export interface PredictionHistory extends Prediction { prediction_id: number }

export interface CustomerQueryParams {
  limit: number;
  offset: number;
  search?: string;
  status?: string;
  risk_level?: string;
  contract_type?: string;
  tenure_min?: number;
  tenure_max?: number;
  churn_probability_min?: number;
  churn_probability_max?: number;
  sort_by?: CustomerSortField;
  sort_order?: SortDirection;
}

export function useCustomersQuery(params: CustomerQueryParams) {
  return useQuery({ queryKey: ["customers", params], queryFn: async () => (await apiClient.get<Page<Customer>>("/api/v1/customers", { params })).data });
}
export function useCustomerQuery(id: string | undefined) {
  return useQuery({ queryKey: ["customer", id], enabled: Boolean(id), queryFn: async () => (await apiClient.get<CustomerDetail>(`/api/v1/customers/${encodeURIComponent(id!)}`)).data });
}
export function useCustomerHistoryQuery(id: string | undefined, page: number) {
  return useQuery({ queryKey: ["customer-history", id, page], enabled: Boolean(id), queryFn: async () => (await apiClient.get<Page<PredictionHistory>>(`/api/v1/customers/${encodeURIComponent(id!)}/predictions`, { params: { limit: 10, offset: (page - 1) * 10 } })).data });
}
