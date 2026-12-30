import Link from "next/link";
import { getDashboard } from "@/lib/data";
import { dayTime } from "@/lib/format";
import { CHANNEL_URL } from "@/lib/videos";
import s from "./footer.module.css";

export async function Footer() {
  const { broker_environment, generated_at_utc } = await getDashboard();
  return (
    <footer className={`wrap ${s.footer}`}>
      <p>
        WarrenBOTfett is an experiment.{" "}
        {broker_environment === "demo" ? "It trades practice money in a Trading 212 demo account. " : ""}
        Nothing here is investment advice.
      </p>
      <p>
        {/* `refresh-website.yml` looks for this exact `dateTime` to tell a new page from an old one. */}
        Last updated <time dateTime={generated_at_utc}>{dayTime(generated_at_utc)}</time>
      </p>
      <Link href="/privacy">Privacy and terms</Link>
      <a href={CHANNEL_URL}>Videos on YouTube</a>
      <a href="https://github.com/scheuclu/WarrenBOTfett">Source on GitHub</a>
    </footer>
  );
}
