import type { Metadata } from "next";
import { Page } from "@/components/page";
import prose from "@/components/prose.module.css";
import inner from "../inner.module.css";
import s from "./privacy.module.css";

export const metadata: Metadata = {
  title: "Privacy and terms",
  description: "What this website and the WarrenBOTfett video uploader do with data, and the terms for using them.",
};

export default function Privacy() {
  return (
    <Page>
      <div className={`wrap ${inner.head}`}>
        <h1>Privacy and terms</h1>
        <p className={inner.lede}>
          There are no accounts and no ads here, and the site itself sets no cookies. This page covers the website and the small program that posts the bot&apos;s videos on
          YouTube.
        </p>
      </div>

      <div className={`wrap ${s.sections}`}>
        <section>
          <h2>This website</h2>
          <div className={prose.prose}>
            <p>
              Visits are counted with Vercel Web Analytics, which sets no cookies. It records the page, the time, the site you came from, your
              country, region and city, and your type of device, browser and system. It recognises a visit by a code made from the request and
              discards that code after 24 hours. The counts are not tied to you or your IP address.
            </p>
            <p>
              Videos come from YouTube, and nothing is loaded from there until you press play. From then on Google receives your IP address and
              can store data on your device, as described in the <a href="https://policies.google.com/privacy">Google Privacy Policy</a>.
            </p>
            <p>If you choose the light or dark look, your browser remembers it. That choice never leaves your device.</p>
            <p>
              Vercel hosts the site and receives your IP address to deliver it, as described in{" "}
              <a href="https://vercel.com/legal/privacy-policy">Vercel&apos;s privacy policy</a>.
            </p>
          </div>
        </section>

        <section>
          <h2>The video uploader</h2>
          <div className={prose.prose}>
            <p>
              WarrenBOTfett posts its videos through YouTube API Services. The program is used only by the owner of the WarrenBOTfett channel. It
              can upload videos and read the name of that channel, to be sure it posts in the right place. It does not collect anything about
              viewers.
            </p>
            <p>
              It stores one permission from Google, encrypted, and shares it with nobody. The owner can withdraw it at any time in the{" "}
              <a href="https://security.google.com/settings/security/permissions">Google security settings</a>. Google&apos;s own rules are in the{" "}
              <a href="https://policies.google.com/privacy">Google Privacy Policy</a>.
            </p>
          </div>
        </section>

        <section id="terms">
          <h2>Terms</h2>
          <div className={prose.prose}>
            <p>
              WarrenBOTfett is an experiment. An AI writes what you read and hear, and it can be wrong. Nothing here is investment advice, and
              nothing is guaranteed to be correct or available. It is not affiliated with Warren Buffett or Berkshire Hathaway.
            </p>
            <p>
              Watching the videos and using the uploader is subject to the <a href="https://www.youtube.com/t/terms">YouTube Terms of Service</a>.
            </p>
          </div>
        </section>

        <section>
          <h2>Questions</h2>
          <div className={prose.prose}>
            <p>
              Ask by <a href="https://github.com/scheuclu/WarrenBOTfett/issues">opening an issue on GitHub</a>. Issues are public, so leave out
              anything private.
            </p>
            <p>Last changed on 30 December 2026.</p>
          </div>
        </section>
      </div>
    </Page>
  );
}
