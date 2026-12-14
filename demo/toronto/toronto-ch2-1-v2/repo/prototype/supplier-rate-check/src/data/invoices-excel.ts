import { ExcelOnline_Business_Service } from "../../generated";
import type { Page } from "@/components/paged-list";
import { calendarDay, logConnectorFailure } from "@/lib/connector-safety";

// Live invoice source: "Annterra invoice export - Finance.xlsx" in Efe's OneDrive,
// Excel table "InvoiceExport", read through the Excel Online (Business) connector.
// To connect another system, replace fetchInvoicePage with one that returns the same Invoice shape.
const SOURCE = "me";
const DRIVE = "<YOUR_DRIVE_ID>" // set to the drive that holds the invoice workbook;
const FILE = "<YOUR_FILE_ID>" // set to the invoice workbook item id;
const TABLE_NAME = "InvoiceExport";
export const PAGE_SIZE = 250; // GetItems returns at most 256 rows per call

export const invoiceCacheKey = ["excel", DRIVE, FILE, TABLE_NAME, PAGE_SIZE] as const;

const COLUMNS = [
  "Invoice Number",
  "Invoice Date",
  "Supplier",
  "Supplier ID",
  "PO Number",
  "Product",
  "SKU",
  "Bottles",
  "Unit Price Billed (USD)",
  "Line Total (USD)",
  "Currency",
  "Payment Terms",
  "Status",
] as const;

export interface Invoice {
  invoiceNumber: string;
  invoiceDay: string;
  supplier: string;
  supplierId: string;
  poNumber: string;
  product: string;
  sku: string;
  bottles: number;
  unitPriceBilled: number;
  lineTotal: number;
  currency: string;
  paymentTerms: string;
  status: string;
}

function isRowObject(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function isSystemField(key: string): boolean {
  return key.startsWith("@") || key === "ItemInternalId" || key === "dynamicProperties";
}

function getRowProps(row: unknown, confirmedColumns: readonly string[]): Record<string, unknown> {
  if (!isRowObject(row)) throw new Error("Unexpected Excel row shape.");
  if (confirmedColumns.length === 0) throw new Error("No confirmed workbook columns.");
  if (confirmedColumns.some(isSystemField)) {
    throw new Error("Unsupported system-like workbook header.");
  }
  if (Object.prototype.hasOwnProperty.call(row, "dynamicProperties") && !isRowObject(row.dynamicProperties)) {
    throw new Error("Unexpected Excel dynamicProperties shape.");
  }
  const nested = isRowObject(row.dynamicProperties) ? row.dynamicProperties : {};
  const entries: [string, unknown][] = [];
  for (const key of confirmedColumns) {
    const flat = Object.prototype.hasOwnProperty.call(row, key);
    const wrapped = Object.prototype.hasOwnProperty.call(nested, key);
    if (flat && wrapped && !Object.is(row[key], nested[key])) {
      throw new Error("Conflicting Excel row representations.");
    }
    if (!flat && !wrapped) {
      throw new Error("Missing confirmed workbook column in Excel row.");
    }
    entries.push([key, flat ? row[key] : nested[key]]);
  }
  return Object.fromEntries(entries);
}

function matchExcelTable(data: unknown, requestedName: string): Record<string, unknown> {
  const target = requestedName.trim().toLowerCase();
  if (!target) throw new Error("Excel table selection is required.");
  const entries: unknown = Array.isArray(data)
    ? data
    : isRowObject(data) ? data.value : undefined;
  if (!Array.isArray(entries)) throw new Error("Unexpected GetTables response shape.");
  const tables = entries.filter(isRowObject);
  if (tables.length !== entries.length) throw new Error("Unexpected GetTables entry shape.");

  const matches = tables.filter((table) => {
    const names = [table.Name, table.name, table.DisplayName, table.displayName]
      .filter((name): name is string => typeof name === "string" && name.trim().length > 0);
    if (names.length === 0) throw new Error("GetTables entry has no recognized table name.");
    return names.some((name) => name.trim().toLowerCase() === target);
  });
  if (matches.length === 0) throw new Error("Selected table not found in this GetTables page.");
  if (matches.length !== 1) throw new Error("Excel table selection is ambiguous.");
  return matches[0];
}

let tableLocator: Promise<string> | undefined;

function resolveTable(): Promise<string> {
  if (!tableLocator) {
    tableLocator = (async () => {
      const result = await ExcelOnline_Business_Service.GetTables(SOURCE, DRIVE, FILE);
      if (!result.success) {
        logConnectorFailure("ExcelOnline_Business_Service.GetTables", "action", result.error);
        throw result.error;
      }
      const table = matchExcelTable(result.data, TABLE_NAME);
      const runtimeName = table.Name ?? table.name;
      if (typeof runtimeName !== "string" || runtimeName.trim() === "") {
        throw new Error("Excel table has no runtime name.");
      }
      return runtimeName;
    })();
    tableLocator.catch(() => {
      tableLocator = undefined;
    });
  }
  return tableLocator;
}

function text(value: unknown, field: string): string {
  if (typeof value === "string") return value.trim();
  if (typeof value === "number") return String(value);
  if (value === null || value === undefined) return "";
  throw new Error(`Unexpected value in ${field}.`);
}

function num(value: unknown, field: string): number {
  if (typeof value === "number" && Number.isFinite(value)) return value;
  if (typeof value === "string") {
    const cleaned = value.replace(/[,$\s]/g, "");
    if (cleaned !== "" && Number.isFinite(Number(cleaned))) return Number(cleaned);
  }
  throw new Error(`Unexpected number in ${field}.`);
}

const EXCEL_EPOCH = Date.UTC(1899, 11, 30);

function excelDay(value: unknown): string {
  const serial =
    typeof value === "number"
      ? value
      : typeof value === "string" && /^\d+(\.\d+)?$/.test(value.trim())
        ? Number(value.trim())
        : undefined;
  if (serial !== undefined) {
    return calendarDay(new Date(EXCEL_EPOCH + Math.floor(serial) * 86_400_000));
  }
  if (typeof value === "string") {
    const us = /^(\d{1,2})\/(\d{1,2})\/(\d{4})$/.exec(value.trim());
    if (us) return calendarDay(`${us[3]}-${us[1].padStart(2, "0")}-${us[2].padStart(2, "0")}`);
    return calendarDay(value.trim().slice(0, 10));
  }
  throw new Error("Unexpected value in Invoice Date.");
}

function toInvoice(row: unknown): Invoice {
  const p = getRowProps(row, COLUMNS);
  return {
    invoiceNumber: text(p["Invoice Number"], "Invoice Number"),
    invoiceDay: excelDay(p["Invoice Date"]),
    supplier: text(p["Supplier"], "Supplier"),
    supplierId: text(p["Supplier ID"], "Supplier ID"),
    poNumber: text(p["PO Number"], "PO Number"),
    product: text(p["Product"], "Product"),
    sku: text(p["SKU"], "SKU"),
    bottles: num(p["Bottles"], "Bottles"),
    unitPriceBilled: num(p["Unit Price Billed (USD)"], "Unit Price Billed (USD)"),
    lineTotal: num(p["Line Total (USD)"], "Line Total (USD)"),
    currency: text(p["Currency"], "Currency"),
    paymentTerms: text(p["Payment Terms"], "Payment Terms"),
    status: text(p["Status"], "Status"),
  };
}

export async function fetchInvoicePage(
  cursor: number | undefined,
): Promise<Page<Invoice, number>> {
  const offset = cursor ?? 0;
  const table = await resolveTable();
  const result = await ExcelOnline_Business_Service.GetItems(
    SOURCE,
    DRIVE,
    FILE,
    table,
    undefined,
    undefined,
    PAGE_SIZE + 1,
    offset,
  );
  if (!result.success) {
    logConnectorFailure("ExcelOnline_Business_Service.GetItems", "action", result.error);
    throw result.error;
  }
  const raw: unknown = result.data;
  const list = isRowObject(raw) ? raw.value : Array.isArray(raw) ? raw : undefined;
  if (!Array.isArray(list)) throw new Error("Unexpected GetItems response shape.");
  const hasMore = list.length > PAGE_SIZE;
  const rows = list
    .slice(0, PAGE_SIZE)
    .map(toInvoice);
  return {
    rows,
    continuation: hasMore
      ? { kind: "available", cursor: offset + PAGE_SIZE }
      : { kind: "none" },
  };
}
