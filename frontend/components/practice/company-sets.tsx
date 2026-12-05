"use client";

import { useMemo } from "react";
import { Bookmark, Menu, LucideIcon } from "lucide-react";

type Company = {
  id: string;
  name: string;
  type: string;
  sector: string;
  location: string;
  note: string;
};

type CompanyType = {
  id: string;
  title: string;
  desc: string;
};

const COMPANY_TYPES: CompanyType[] = [
  { id: "startup", title: "Startup", desc: "A small team moving fast, with room to try many things." },
  { id: "product", title: "Product company", desc: "A team that builds and improves one main product." },
  { id: "service", title: "Service company", desc: "A team that builds solutions for different clients." },
  { id: "enterprise", title: "Large enterprise", desc: "A big company with clear teams and established ways of working." },
  { id: "research", title: "Research lab", desc: "A place to explore new ideas, often with senior mentors." },
  { id: "government", title: "Government or public sector", desc: "Work on services that help communities and citizens." },
];

const COMPANIES: Company[] = [
  { id: "northstar-labs", name: "Northstar Labs", type: "startup", sector: "Applied AI", location: "Bengaluru", note: "A small team shipping useful AI tools." },
  { id: "brightloop", name: "Brightloop", type: "startup", sector: "Education", location: "Remote", note: "A young product for learners and teachers." },
  { id: "quiet-desk", name: "Quiet Desk", type: "product", sector: "Software", location: "Hyderabad", note: "A calm workspace tool used by small teams." },
  { id: "pixel-harbor", name: "Pixel Harbor", type: "product", sector: "Design tools", location: "Mumbai", note: "Simple design software with a friendly team." },
  { id: "bridgeworks", name: "Bridgeworks", type: "service", sector: "IT services", location: "Pune", note: "Builds client projects across many domains." },
  { id: "cobalt-systems", name: "Cobalt Systems", type: "service", sector: "Consulting", location: "Delhi", note: "A good place to see many kinds of systems." },
  { id: "atlas-cloud", name: "Atlas Cloud", type: "enterprise", sector: "Cloud", location: "Bengaluru", note: "Large-scale infrastructure with structured teams." },
  { id: "meridian-bank", name: "Meridian Bank", type: "enterprise", sector: "Banking", location: "Mumbai", note: "A stable place to learn how big systems run." },
  { id: "aster-research", name: "Aster Research", type: "research", sector: "AI research", location: "Bengaluru", note: "Friendly lab focused on useful machine learning." },
  { id: "signal-lab", name: "Signal Lab", type: "research", sector: "Robotics", location: "Delhi", note: "Hands-on prototypes with close mentorship." },
  { id: "civic-tech-office", name: "Civic Tech Office", type: "government", sector: "Public services", location: "Delhi", note: "Digital tools that help local communities." },
  { id: "national-data-cell", name: "National Data Cell", type: "government", sector: "Open data", location: "Remote", note: "Public data projects with a clear purpose." },
];

export function CompanySets() {
  const grouped = useMemo(() => {
    const result: Record<string, Company[]> = {};
    for (const company of COMPANIES) {
      const type = COMPANY_TYPES.find((t) => t.id === company.type);
      const key = type?.title || company.type;
      if (!result[key]) result[key] = [];
      result[key].push(company);
    }
    return result;
  }, []);

  return (
    <main className="p-4 sm:p-6 lg:p-8">
      <h1 className="text-xl font-semibold text-[#0F172A] mb-6">Company Sets</h1>
      <div className="grid grid-cols-1 gap-6 md:grid-cols-2 lg:grid-cols-3">
        {COMPANY_TYPES.map((type) => (
          <div
            key={type.id}
            className={`rounded-2xl border border-[#E2E8F0] bg-white p-4 flex flex-col items-start gap-2`}
          >
            <div className="flex items-center gap-2">
              <Bookmark className="h-4 w-4 text-[#16A34A]" />
              <span className="text-sm font-medium text-[#0F172A]">{type.title}</span>
            </div>
            <p className="text-xs text-[#64748B] capitalize">{type.desc}</p>
          </div>
        ))}
      </div>

      <div className="mt-8 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
        {COMPANIES.map((company) => (
          <div
            key={company.id}
            className={`rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-3 text-sm flex items-start gap-2 cursor-pointer hover:bg-white transition-colors`}
            onClick={() => alert(`View ${company.name} problems`)}
          >
            <Bookmark
              className={`h-3.5 w-3.5 ${
                Math.random() > 0.5 ? "text-[#2563EB]" : "text-transparent"
              }`}
            />
            <span className="font-medium text-[#0F172A]">{company.name}</span>
            <div className="text-xs text-[#64748B] ml-auto">{company.sector} · {company.location}</div>
          </div>
        ))}
      </div>
    </main>
  );
}
