import { isOut, isOwned, statusLabel } from "@/lib/bot";
import s from "./status.module.css";

/** Filled when the bot owns it, open while it waits, struck out when it has moved on. */
export function Status({ status }: { status: string }) {
  const kind = isOwned({ status }) ? "owned" : isOut({ status }) ? "out" : status === "APPROVED" ? "ready" : "waiting";
  return (
    <span className={s.status} data-kind={kind}>
      {statusLabel(status)}
    </span>
  );
}
