import type { Metadata } from "next";
import { Figures } from "@/components/figures";
import { Fold } from "@/components/fold";
import { Glyph } from "@/components/glyph";
import { Marked } from "@/components/marked";
import { Page } from "@/components/page";
import { Progress } from "@/components/progress";
import { Prose } from "@/components/prose";
import { Rules } from "@/components/rules";
import { getDashboard } from "@/lib/data";
import { day } from "@/lib/format";
import { checklist, gauges, lean } from "@/lib/notes";
import { humanize, numberedItems } from "@/lib/text";
import inner from "../inner.module.css";
import s from "./plan.module.css";

export const metadata: Metadata = {
  title: "Plan",
  description: "The strategy WarrenBOTfett wrote for itself, its open research, and the lessons it has saved.",
};

const taskRank = (status: string) => ["IN_PROGRESS", "PENDING", "DONE"].indexOf(status) >>> 0;

export default async function Plan() {
  const { strategic_plan: plan, research_tasks, episodic_memories } = await getDashboard();
  const tasks = research_tasks.toSorted((a, b) => taskRank(a.status) - taskRank(b.status) || b.priority - a.priority);
  const lessons = episodic_memories.filter((memory) => memory.memory_type !== "DECISION");

  return (
    <Page>
      <div className={`wrap ${inner.head}`}>
        <h1>{plan ? `The plan for ${plan.period_label.replace(/\s*\(.*\)$/, "")}` : "No plan yet"}</h1>
        {plan ? (
          <p className={inner.lede}>
            The bot writes its own strategy and has to follow it. It last revised this one on {day(plan.updated_at)}.
          </p>
        ) : null}
      </div>

      {plan ? (
        <>
          <section className={`wrap ${s.first}`}>
            <h2>How it reads the market</h2>
            <div className={`panel ${s.market}`}>
              <Figures
                items={gauges(plan.macro_regime_view).map(({ label, value, note }) => ({
                  label,
                  value: note ? (
                    <>
                      {value} <small>{note}</small>
                    </>
                  ) : (
                    value
                  ),
                }))}
              />
              <p>{humanize(plan.macro_regime_view)}</p>
            </div>
          </section>

          <div className={`wrap ${inner.section} ${s.split}`}>
            <section>
              <h2>Rules it set itself</h2>
              <Rules items={numberedItems(plan.active_rules_summary).map((rule) => ({ text: humanize(rule) }))} />
            </section>
            <section>
              <h2>Where it leans</h2>
              <div className={`panel ${s.leans}`}>
                <p className={s.scale} aria-hidden="true">
                  <span>Avoid</span>
                  <span>Neutral</span>
                  <span>Favour</span>
                </p>
                <dl>
                  {Object.entries(plan.sector_tilts).map(([sector, note]) => {
                    const stance = lean(note);
                    return (
                      <div key={sector}>
                        <dt>{sector.replaceAll("_", " ")}</dt>
                        <dd className={s.note}>{humanize(note)}</dd>
                        <dd className={s.meter} aria-hidden="true">
                          {stance === null ? null : <i style={{ left: `${(stance + 2) * 25}%` }} />}
                        </dd>
                      </div>
                    );
                  })}
                </dl>
              </div>
            </section>
          </div>
        </>
      ) : null}

      {tasks.length > 0 ? (
        <section className={`wrap ${inner.section}`}>
          <h2>Homework</h2>
          <div className={`panel ${s.folds}`}>
            {tasks.map((task) => {
              const steps = checklist(task.checklist, task.status === "DONE");
              const done = steps.filter((step) => step.done).length;
              return (
                <Fold
                  key={task.id}
                  title={task.title}
                  mark={<Progress done={done} total={steps.length} />}
                  aside={task.status === "DONE" ? "Done" : steps.length > 0 ? `${done} of ${steps.length} done` : "Not started"}
                >
                  {steps.length > 0 ? (
                    <ul className={s.steps}>
                      {steps.map((step) => (
                        <li key={step.text} data-done={step.done}>
                          <Marked>{humanize(step.text)}</Marked>
                        </li>
                      ))}
                    </ul>
                  ) : null}
                  {task.findings_markdown ? (
                    <>
                      <h3 className={s.found}>What it found</h3>
                      <Prose>{task.findings_markdown}</Prose>
                    </>
                  ) : null}
                </Fold>
              );
            })}
          </div>
        </section>
      ) : null}

      {lessons.length > 0 ? (
        <section className={`wrap ${inner.section}`}>
          <h2>Lessons it wants to remember</h2>
          <div className={`panel ${s.folds}`}>
            {lessons.map((lesson) => (
              <Fold
                key={lesson.id}
                title={humanize(lesson.title.replace(/^Lesson:\s*/, ""))}
                mark={<Glyph kind="lesson" small />}
                aside={day(lesson.created_at)}
              >
                <Prose>{lesson.summary}</Prose>
              </Fold>
            ))}
          </div>
        </section>
      ) : null}
    </Page>
  );
}
