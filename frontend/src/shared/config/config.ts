export const ROUTES = {
  dashboard: "/",
  customers: "/customers",
  network: "/network",
  customerDetail: (customerId: string) => `/customers/${customerId}`,
  models: "/models",
  modelDetail: (modelId: string) => `/models/${encodeURIComponent(modelId)}`,
  modelVersionDetail: (modelId: string, versionId: string) =>
    `/models/${encodeURIComponent(modelId)}/versions/${encodeURIComponent(versionId)}`,
  etl: "/etl",
  networkWindow: "/network/window",
  networkWindowDetail: (fragmentId: string) =>
    `/network/window?fragment_id=${encodeURIComponent(fragmentId)}`,
} as const;

export const API_ENDPOINTS = {
  etl: {
    batches: "/api/v1/etl/batches",
    issues: "/api/v1/etl/issues",
  },
  models: {
    catalog: "/api/v1/models",
    detail: (modelId: string) => `/api/v1/models/${encodeURIComponent(modelId)}`,
    champion: (modelId: string) =>
      `/api/v1/models/${encodeURIComponent(modelId)}/champion`,
    runs: "/api/v1/prediction-runs",
  },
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
    summary: "/api/v1/network/summary",
    sourceFiles: "/api/v1/network/source-files",
    fragments: "/api/v1/network/fragments",
    fragmentDetail: (fragmentId: string) =>
      `/api/v1/network/fragments/${fragmentId.split("/").map(encodeURIComponent).join("/")}`,
    fragmentSeriesAll: "/api/v1/network/fragment-series/all",
  },
} as const;

export const UI_CONFIG = {
  defaultPageSize: 50,
  jobPollIntervalMs: 3000,
  healthPollIntervalMs: 30_000,
  storageKeys: {
    predictionJob: (domain: "customers" | "network") =>
      `prediction-job:${domain}`,
    predictionJobModel: (modelId: string) => `prediction-job:model:${modelId}`,
    predictionJobVersion: (versionId: string) =>
      `prediction-job:version:${versionId}`,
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
  "PRB_Utilization_UL",
  "UL_NumberOfPackets",
  "DL_NumberOfPackets",
] as const;

export type NetworkKpi = (typeof NETWORK_KPIS)[number];
