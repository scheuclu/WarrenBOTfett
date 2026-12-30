import type { Metadata } from "next";
import { Countdown } from "@/components/countdown";
import { Episode } from "@/components/episode";
import { Holdings } from "@/components/holdings";
import { NextSession } from "@/components/next-session";
import { Page } from "@/components/page";
import { Race } from "@/components/race";
import { SessionCard } from "@/components/session-card";
import { Waiting } from "@/components/waiting";
import { findSession, isCashLike, isOut, isOwned, isSession } from "@/lib/bot";
import { getDashboard, getNextSession, getVideos } from "@/lib/data";
import { day, dayTime, money } from "@/lib/format";
import { toRace } from "@/lib/race";
import { investedSentence, standingText } from "@/lib/standing";
import s from "./home.module.css";

export async function generateMetadata(): Promise<Metadata> {
  const { analytics } = await getDashboard();
  return { title: { absolute: `${standingText(analytics.cumulative_alpha_pct)}, WarrenBOTfett` } };
}

export default async function Home() {
  const data = await getDashboard();
  const { analytics, equity_curve } = data;
  const currency = analytics.account_ccy;
  const next = await getNextSession();
  const latest = data.recent_runs.find(isSession);
  const [video] = await getVideos();
  const waiting = data.theses.filter((thesis) => !isOwned(thesis) && !isOut(thesis));
  const cashLikePct = data.latest_positions.filter(isCashLike).reduce((sum, fund) => sum + fund.weight_pct, 0);

  return (
    <Page>
      <Race points={toRace(equity_curve)}>
        <p>
          WarrenBOTfett is an AI that researches, picks and trades stocks on its own. It started on{" "}
          {day(analytics.inception_date)} with {money(equity_curve[0].total_nav, currency, 0)}
          {data.broker_environment === "demo" ? " of practice money" : ""}, and the only question is whether it can beat
          the index.
        </p>
      </Race>

      <section className={`wrap ${s.section}`}>
        <h2>{investedSentence(analytics.cash_weight_pct + cashLikePct)}</h2>
        <Holdings data={data} />
      </section>

      {video ? (
        <section className={`wrap ${s.section}`}>
          <h2>Its latest video</h2>
          <Episode video={video} session={findSession(data.recent_runs, String(video.session))} />
        </section>
      ) : null}

      <div className={`wrap ${s.section} ${s.pair}`}>
        {latest ? (
          <section>
            <h2>The last thing it did</h2>
            <SessionCard run={latest} data={data} dated />
          </section>
        ) : null}
        {next ? (
          <section>
            <h2>What it does next</h2>
            <NextSession session={next} title={<Countdown at={next.wake_at_utc} />} when={dayTime(next.wake_at_utc)} />
          </section>
        ) : null}
      </div>

      {waiting.length > 0 ? (
        <section className={`wrap ${s.section}`}>
          <h2>What it is waiting to buy</h2>
          <Waiting theses={waiting} data={data} />
        </section>
      ) : null}
    </Page>
  );
}
