import type { ReactNode } from "react";
import { Modal } from "antd";

interface FullscreenModalProps {
  open: boolean;
  title: ReactNode;
  onClose: () => void;
  children: ReactNode;
}

export function FullscreenModal({
  open,
  title,
  onClose,
  children,
}: FullscreenModalProps) {
  return (
    <Modal
      open={open}
      title={title}
      footer={null}
      onCancel={onClose}
      width="94vw"
      style={{ top: 16 }}
      styles={{ body: { height: "calc(100vh - 150px)", overflow: "auto" } }}
      destroyOnHidden
    >
      {children}
    </Modal>
  );
}
