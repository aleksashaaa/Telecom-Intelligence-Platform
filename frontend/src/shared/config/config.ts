export const ROUTES = {
  dashboard: "/",
  customers: "/customers",
  network: "/network",
  customerDetail: (customerId: string) => `/customers/${customerId}`,
  models: "/models",
  etl: "/etl",
} as const;

export const API_ENDPOINTS = {
  health: "/health",
  dashboard: {
    summary: "/api/v1/dashboard/summary",
  },
  predictionJobs: {
    submit: (domain: "customers" | "network") =>
      `/api/v1/${domain}/prediction-jobs`,
    detail: (jobId: string) => `/api/v1/prediction-jobs/${jobId}`,
  },
  network: {
    sourceFiles: "/api/v1/network/source-files",
    fragments: "/api/v1/network/fragments",
    fragmentDetail: (fragmentId: string) =>
      `/api/v1/network/fragments/${fragmentId.split("/").map(encodeURIComponent).join("/")}`,
    fragmentSeries: "/api/v1/network/fragment-series",
  },
} as const;

export const UI_CONFIG = {
  defaultPageSize: 50,
  jobPollIntervalMs: 3000,
  healthPollIntervalMs: 30_000,
  storageKeys: {
    predictionJob: (domain: "customers" | "network") =>
      `prediction-job:${domain}`,
    networkFragmentJobs: "network-fragment-jobs",
  },
} as const;

export const NETWORK_KPIS = [
  "RSRP",
  "DL_BLER",
  "DL_MCS",
  "UL_BLER",
  "UL_MCS",
  "UL_NPRB",
  "UL_SNR",
  "TX_Bytes",
  "RX_Bytes",
  "Estimated_UL_Buffer",
  "PRBs_DL_Current",
  "PRBs_UL_Current",
  "PRB_Utilization_DL",
  "UL_NumberOfPackets",
  "DL_NumberOfPackets",
] as const;
