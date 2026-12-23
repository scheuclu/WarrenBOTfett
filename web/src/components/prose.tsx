import Markdown from "react-markdown";
import { tidyMarkdown } from "@/lib/text";
import s from "./prose.module.css";

/** The bot's own words. It wraps numbers in code ticks, which read better as plain figures. */
export function Prose({ children }: { children: string }) {
  return (
    <div className={s.prose}>
      <Markdown components={{ code: ({ children: text }) => <span className={s.figure}>{text}</span> }}>
        {tidyMarkdown(children)}
      </Markdown>
    </div>
  );
}
