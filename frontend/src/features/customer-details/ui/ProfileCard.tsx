/**
 * Customer Profile Card Component
 */

import { Card, Descriptions } from "antd";

import type { CustomerDetail } from "@/entities/customer/api/customerApi";
import { CustomerStatusTag } from "@/entities/customer/ui/CustomerStatusTag";

type ProfileCardProps = Pick<
  CustomerDetail,
  "profile" | "location" | "status" | "contract_type" | "payment_method"
>;

const display = (value: string | null | undefined) => value ?? "—";

export function ProfileCard({
  profile,
  location,
  status,
  contract_type,
  payment_method,
}: ProfileCardProps) {
  return (
    <Card title="Profile" style={{ height: "100%", width: "100%" }}>
      <Descriptions column={{ xs: 1, sm: 1, md: 1, lg: 1 }} size="small">
        <Descriptions.Item label="Status">
          <CustomerStatusTag status={status?.status} />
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
