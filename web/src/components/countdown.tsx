"use client";

import { useSyncExternalStore } from "react";
import { dayTime } from "@/lib/format";
import { Digits } from "./digits";

const subscribe = (notify: () => void) => {
  const timer = setInterval(notify, 1000);
  return () => clearInterval(timer);
};
const nowInSeconds = () => Math.floor(Date.now() / 1000);

/** Live time until `at`. Renders the plain date on the server and until hydration. */
export function Countdown({ at }: { at: string }) {
  const now = useSyncExternalStore(subscribe, nowInSeconds, () => null);
  if (now === null) return <time dateTime={at}>{dayTime(at)}</time>;

  const seconds = Math.floor(Date.parse(at) / 1000) - now;
  if (seconds <= 0) return <time dateTime={at}>Any minute now</time>;

  const hours = Math.floor(seconds / 3600);
  if (hours >= 48) return <time dateTime={at}>{Math.round(hours / 24)} days</time>;

  const two = (value: number) => String(value).padStart(2, "0");
  const minutes = Math.floor((seconds % 3600) / 60);
  return (
    <time dateTime={at}>
      <Digits value={`${hours}h ${two(minutes)}m ${two(seconds % 60)}s`} />
    </time>
  );
}
