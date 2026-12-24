/**
 * Customer Profile Card Component
 */

import { Card, Descriptions } from "antd";

interface ProfileCardProps {
  profile: {
    gender: string;
    tenure_months: number;
    internet_service_type: string;
  };
  location: {
    city: string;
    state: string;
    country: string;
    zip_code: string;
  };
  status?: {
    status: string;
    cltv: string | null;
  };
  contract_type: string;
  payment_method: string;
}

const display = (value: string | null | undefined) => value ?? "—";

export function ProfileCard({
  profile,
  location,
  status,
  contract_type,
  payment_method,
}: ProfileCardProps) {
  return (
    <Card title="Profile" style={{ height: "100%" }}>
      <Descriptions column={{ xs: 1, sm: 2, md: 3, lg: 4 }} size="small">
        <Descriptions.Item label="Status">
          {status?.status ?? "—"}
        </Descriptions.Item>
        <Descriptions.Item label="Location">
          {`${location.city}, ${location.state}, ${location.country} ${location.zip_code}`}
        </Descriptions.Item>
        <Descriptions.Item label="Gender">{profile.gender}</Descriptions.Item>
        <Descriptions.Item label="Tenure">
          {profile.tenure_months} months
        </Descriptions.Item>
        <Descriptions.Item label="Contract">{contract_type}</Descriptions.Item>
        <Descriptions.Item label="Internet">
          {profile.internet_service_type}
        </Descriptions.Item>
        <Descriptions.Item label="Payment method">
          {payment_method}
        </Descriptions.Item>
        <Descriptions.Item label="CLTV">
          {display(status?.cltv)}
        </Descriptions.Item>
      </Descriptions>
    </Card>
  );
}
