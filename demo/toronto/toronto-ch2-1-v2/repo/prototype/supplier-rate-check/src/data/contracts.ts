// Contract reference data, transcribed from the agreements in Efe's OneDrive.
// To connect a contract system later, replace these constants with a loader
// that returns the same shapes.

export type ContractId = "amendment-2" | "msa" | "allerveo";

export interface Contract {
  id: ContractId;
  title: string;
  shortTitle: string;
  number: string;
  file: string;
  status: "In force" | "Executed – first invoice pending";
  product: string;
  sku: string;
  facts: { label: string; value: string }[];
  signatories?: { caldova: string; supplier: string };
  /** Rate terms that a rate check can use; undefined when the contract has no usable price. */
  rate?: {
    baseRate: number; // USD per bottle before the new rate takes effect
    newRate?: number; // USD per bottle from the effective date
    defaultEffectiveDay?: string; // YYYY-MM-DD
  };
  volumeCapPerMonth?: number;
}

export const supplier = {
  id: "SUP-0417",
  name: "Annterra Pharma",
  legalName: "Annterra Pharma Ltd",
};

export const contracts: Contract[] = [
  {
    id: "amendment-2",
    title: "MSA Amendment 2",
    shortTitle: "MSA Amendment 2",
    number: "Amendment No. 2 to CAL-MSA-ANN-2024-07",
    file: "Annterra MSA Amendment 2.docx",
    status: "In force",
    product: "Tralvexa 20 mg film-coated tablets, 30-count HDPE bottle",
    sku: "TRX-20-30",
    facts: [
      { label: "Rate change", value: "$3.85 → $3.40 per bottle" },
      { label: "Effective", value: "1 Oct 2026 (product delivered on or after)" },
      { label: "Volume cap", value: "46,000 bottles / month (unchanged)" },
      { label: "Signed", value: "18 Sep 2026" },
    ],
    signatories: {
      caldova: "Efe Abugo, Sourcing Lead (Supply Chain)",
      supplier: "Fiona Callaghan, Director of Commercial Contracting",
    },
    rate: { baseRate: 3.85, newRate: 3.4, defaultEffectiveDay: "2026-10-01" },
    volumeCapPerMonth: 46000,
  },
  {
    id: "msa",
    title: "Annterra Master Supply Agreement",
    shortTitle: "Master Supply Agreement",
    number: "CAL-MSA-ANN-2024-07",
    file: "Annterra Master Supply Agreement.docx",
    status: "In force",
    product: "Tralvexa 20 mg film-coated tablets, 30-count HDPE bottle",
    sku: "TRX-20-30",
    facts: [
      { label: "Effective", value: "1 Jul 2024, 3-year initial term" },
      { label: "Unit price", value: "$3.85 per bottle (Schedule A)" },
      { label: "Volume cap", value: "46,000 bottles / month" },
      { label: "Payment", value: "Net 45; overbilling credited within 30 days (cl. 5.4)" },
    ],
    signatories: {
      caldova: "Efe Abugo, Sourcing Lead (Supply Chain)",
      supplier: "Fiona Callaghan, Director of Commercial Contracting",
    },
    rate: { baseRate: 3.85 },
    volumeCapPerMonth: 46000,
  },
  {
    id: "allerveo",
    title: "Allerveo Manufacturing and Supply Agreement",
    shortTitle: "Allerveo MSA (new)",
    number: "CAL-MSA-ANN-2026-12",
    file: "Allerveo Manufacturing and Supply Agreement - Annterra.docx",
    status: "Executed – first invoice pending",
    product: "Allerveo 250 mg film-coated tablets, 30-count HDPE bottle",
    sku: "ALV-250-30",
    facts: [
      { label: "Executed", value: "7 Dec 2026" },
      { label: "Committed capacity", value: "50,000 bottles / month" },
      { label: "Unit price", value: "Per awarded RFP response (RFP-2026-ALV-014)" },
      { label: "Invoices", value: "First invoice pending" },
    ],
    signatories: {
      caldova: "Efe Abugo, Sourcing Lead (Supply Chain)",
      supplier: "Fiona Callaghan, Director of Commercial Contracting",
    },
  },
];

export const rateContracts = contracts.filter((c) => c.rate !== undefined);

export function getContract(id: ContractId): Contract {
  const c = contracts.find((x) => x.id === id);
  if (!c) throw new Error(`Unknown contract ${id}`);
  return c;
}

/** Who "Share with Finance" drafts to: Markus Long, Accounts Payable, who sent the invoice export. */
export const financeRecipient = { name: "Finance contact", email: "finance@example.com" } // set to the real Finance recipient;
