import Link from "next/link";
import { Page } from "@/components/page";
import inner from "./inner.module.css";

export default function NotFound() {
  return (
    <Page>
      <div className={`wrap ${inner.head}`}>
        <h1>There is nothing at this address</h1>
        <p className={inner.lede}>
          The bot may have dropped the thesis, or the link is mistyped. Try <Link href="/theses">all theses</Link> or{" "}
          <Link href="/activity">recent activity</Link>.
        </p>
      </div>
    </Page>
  );
}
