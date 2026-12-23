import type { Metadata } from "next";
import { Page } from "@/components/page";
import { ThesisGallery } from "@/components/thesis-gallery";
import { Spark } from "@/components/spark";
import { companyFile, isOut, isOwned, sortTheses } from "@/lib/bot";
import { getDashboard } from "@/lib/data";
import { countOf, money } from "@/lib/format";
import { firstStanding, levelsOf, quoteOf } from "@/lib/levels";
import s from "../inner.module.css";

export const metadata: Metadata = {
  title: "Theses",
  description: "Every company WarrenBOTfett has researched, what it would pay, and why.",
};

export default async function Theses() {
  const data = await getDashboard();
  const { theses } = data;
  return (
    <Page>
      <div className={`wrap ${s.head}`}>
        <h1>{countOf(theses.length, "company", "companies")} it has studied</h1>
        <p className={s.lede}>
          Before it can buy anything, the bot has to write down why, what the company is worth, and what would prove it
          wrong. The more rings in a seal are woven, the more it believes in the company.
        </p>
      </div>
      <div className="wrap">
        <ThesisGallery
          items={sortTheses(theses).map((thesis) => {
            const quote = quoteOf(thesis, data);
            const history = data.price_history[thesis.yf_symbol];
            const levels = quote ? levelsOf(thesis, companyFile(thesis, data), quote.price) : [];
            const waiting = !isOwned(thesis) && !isOut(thesis);
            return {
              symbol: thesis.yf_symbol,
              name: thesis.company_name,
              status: thesis.status,
              conviction: thesis.conviction,
              line:
                (quote && firstStanding(quote.price, levels)) ||
                (waiting && thesis.entry_price_target
                  ? `Would pay ${money(thesis.entry_price_target, thesis.currency)}`
                  : thesis.sector),
              chart: history ? <Spark history={history} target={waiting ? thesis.entry_price_target : null} /> : null,
            };
          })}
        />
      </div>
    </Page>
  );
}
