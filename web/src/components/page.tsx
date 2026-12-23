import { ViewTransition } from "react";

/** Wraps a route's content so moving between pages settles in instead of snapping. */
export function Page({ children }: { children: React.ReactNode }) {
  return (
    <ViewTransition enter="page" exit="page" default="none">
      <main>{children}</main>
    </ViewTransition>
  );
}
