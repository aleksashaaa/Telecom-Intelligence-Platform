import { Tag } from "antd";

import type { FragmentPrediction } from "../api/networkApi";

interface PredictionStatusTagProps {
  prediction: Pick<FragmentPrediction, "is_anomaly"> | null | undefined;
}

export function PredictionStatusTag({ prediction }: PredictionStatusTagProps) {
  if (!prediction) {
    return <Tag>Not analysed</Tag>;
  }
  return (
    <Tag color={prediction.is_anomaly ? "red" : "green"}>
      {prediction.is_anomaly ? "Anomaly" : "Normal"}
    </Tag>
  );
}
