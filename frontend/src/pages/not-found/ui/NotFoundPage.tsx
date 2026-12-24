import { Button, Result } from "antd";
import { useNavigate } from "react-router-dom";

import { ROUTES } from "@/shared/config";

export default function NotFoundPage() {
  const navigate = useNavigate();

  return (
    <Result
      status="404"
      title="404"
      subTitle="Page not found"
      extra={
        <Button type="primary" onClick={() => navigate(ROUTES.dashboard)}>
          Back to dashboard
        </Button>
      }
    />
  );
}
