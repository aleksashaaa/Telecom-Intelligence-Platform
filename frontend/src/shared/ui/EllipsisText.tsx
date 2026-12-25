import { type CSSProperties, type ReactNode, useEffect, useRef, useState } from "react";
import { Tooltip, type TooltipProps } from "antd";

import styles from "./EllipsisText.module.scss";

export interface EllipsisTextProps {
  /** Text or inline content to truncate when overflowing. */
  children: ReactNode;
  /** Optional custom tooltip content; defaults to `children`. */
  tooltip?: ReactNode;
  /** Number of visible lines before truncating (default: 1). */
  rows?: number;
  /** Optional max width (e.g. `200px` or `100%`). */
  maxWidth?: CSSProperties["maxWidth"];
  /** Show tooltip even when text is not truncated. */
  alwaysShowTooltip?: boolean;
  /** Tooltip placement (default: `top`). */
  placement?: TooltipProps["placement"];
  /** Additional CSS class for the text wrapper. */
  className?: string;
}

export function EllipsisText({
  children,
  tooltip,
  rows = 1,
  maxWidth,
  alwaysShowTooltip = false,
  placement = "top",
  className,
}: EllipsisTextProps) {
  const ref = useRef<HTMLSpanElement>(null);
  const [isTruncated, setIsTruncated] = useState(false);

  useEffect(() => {
    const element = ref.current;
    if (!element) return;

    const checkTruncation = () => {
      if (rows === 1) {
        setIsTruncated(element.scrollWidth > element.clientWidth);
      } else {
        setIsTruncated(element.scrollHeight > element.clientHeight);
      }
    };

    checkTruncation();

    const observer = new ResizeObserver(checkTruncation);
    observer.observe(element);
    return () => observer.disconnect();
  }, [children, rows]);

  const isMultiLine = rows > 1;
  const textClassName = [
    styles.text,
    isMultiLine ? styles.multiLine : styles.singleLine,
    className,
  ]
    .filter(Boolean)
    .join(" ");

  const inlineStyle: CSSProperties = {
    ...(maxWidth !== undefined ? { maxWidth } : {}),
    ...(isMultiLine ? { WebkitLineClamp: rows } : {}),
  };

  const content = (
    <span ref={ref} className={textClassName} style={inlineStyle}>
      {children}
    </span>
  );

  const shouldShowTooltip = alwaysShowTooltip || isTruncated;
  if (!shouldShowTooltip) {
    return content;
  }

  return (
    <Tooltip
      title={tooltip ?? children}
      placement={placement}
      classNames={{ root: styles.tooltipOverlay }}
    >
      {content}
    </Tooltip>
  );
}
