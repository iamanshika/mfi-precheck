import { About } from "@/components/About";
import { Footer } from "@/components/Footer";
import { HowItWorks } from "@/components/HowItWorks";
import { Improvement } from "@/components/Improvement";
import { Overview } from "@/components/Overview";
import { Results } from "@/components/Results";
import { PageTabs } from "@/components/Tabs";
import { TryIt } from "@/components/TryIt";
import { loadPageData } from "@/lib/data";

export const dynamic = "force-static";

export default function Page() {
  const data = loadPageData();
  return (
    <>
      <PageTabs
        title="Loan-File Pre-Check"
        tabs={[
          { id: "overview", label: "Overview", content: <Overview data={data} /> },
          {
            id: "try",
            label: "Check a file",
            content: <TryIt samples={data.samples} threshold={data.threshold} model={data.headModel} />,
          },
          { id: "results", label: "Results", content: <Results data={data} /> },
          { id: "improved", label: "How it improved", content: <Improvement data={data} /> },
          { id: "how", label: "How it works", content: <HowItWorks data={data} /> },
          { id: "about", label: "About", content: <About data={data} /> },
        ]}
      />
      <Footer />
    </>
  );
}
