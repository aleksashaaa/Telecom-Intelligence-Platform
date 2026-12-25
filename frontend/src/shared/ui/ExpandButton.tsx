import { ExpandOutlined } from "@ant-design/icons";
import { Button, Tooltip } from "antd";

interface ExpandButtonProps {
  label: string;
  onClick: () => void;
}

export function ExpandButton({ label, onClick }: ExpandButtonProps) {
  return (
    <Tooltip title={label}>
      <Button
        type="text"
        size="small"
        icon={<ExpandOutlined />}
        aria-label={label}
        onClick={(event) => {
          event.stopPropagation();
          onClick();
        }}
      />
    </Tooltip>
  );
}
