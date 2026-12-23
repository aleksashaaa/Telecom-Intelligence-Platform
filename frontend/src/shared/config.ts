export const ROUTES = {
  dashboard: "/",
  customers: "/customers",
  customerDetail: (customerId: string) => `/customers/${customerId}`,
  models: "/models",
  etl: "/etl",
} as const;
