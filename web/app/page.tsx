import { Footer } from "@/components/Footer";
import { Hero } from "@/components/Hero";
import { HowItWorks } from "@/components/HowItWorks";
import { Results } from "@/components/Results";
import { TryIt } from "@/components/TryIt";
import { loadPageData } from "@/lib/data";

export const dynamic = "force-static";

export default function Page() {
  const data = loadPageData();
  return (
    <main>
      <Hero data={data} />
      <TryIt samples={data.samples} threshold={data.threshold} model={data.headModel} />
      <Results data={data} />
      <HowItWorks data={data} />
      <Footer data={data} />
    </main>
  );
}
