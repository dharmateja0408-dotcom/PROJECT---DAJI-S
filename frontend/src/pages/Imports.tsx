import { useEffect, useState, type ChangeEvent, type DragEvent, type FormEvent } from "react";
import {
  AlertCircle,
  CheckCircle2,
  ChevronRight,
  Clock3,
  Database,
  FileSpreadsheet,
  FileText,
  LoaderCircle,
  RefreshCw,
  ShieldCheck,
  UploadCloud,
  XCircle,
} from "lucide-react";
import { isAxiosError } from "axios";
import { useAuth } from "../auth/AuthContext";
import {
  confirmImport,
  getImportDetails,
  listImports,
  uploadImport,
  type DatasetType,
  type ImportBatchDetail,
  type ImportBatchRead,
  type ImportBatchSummary,
} from "../lib/imports";
import "./Imports.css";

const DATASETS: { value: DatasetType; label: string; description: string }[] = [
  {
    value: "products",
    label: "Products",
    description: "Product catalogue, prices and stock settings",
  },
  {
    value: "sales",
    label: "Sales",
    description: "Transactions, quantities, discounts and revenue",
  },
  {
    value: "inventory",
    label: "Inventory",
    description: "Stock snapshots and inventory quantities",
  },
  {
    value: "availability",
    label: "Product Availability",
    description: "Daily product availability and stockout evidence",
  },
  {
    value: "feedback",
    label: "Customer Feedback",
    description: "Ratings, reviews and customer comments",
  },
];

function errorMessage(error: unknown): string {
  if (isAxiosError(error)) {
    const detail = error.response?.data?.detail;

    if (typeof detail === "string") {
      return detail;
    }

    if (Array.isArray(detail)) {
      return detail
        .map((item) => item?.msg ?? "Invalid request")
        .join(", ");
    }

    if (error.response?.status === 401) {
      return "Your session could not be authorized. Please sign in again.";
    }

    if (error.response?.status === 403) {
      return "Your role does not have permission to perform this operation.";
    }

    if (!error.response) {
      return "Could not reach the DAJIS backend. Check that the backend is running.";
    }
  }

  return error instanceof Error ? error.message : "An unexpected error occurred.";
}

function formatDate(value: string | null): string {
  if (!value) return "—";

  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;

  return date.toLocaleString("en-IN", {
    dateStyle: "medium",
    timeStyle: "short",
  });
}

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

function formatCell(value: unknown): string {
  if (value === null || value === undefined || value === "") return "—";

  if (typeof value === "object") {
    try {
      return JSON.stringify(value);
    } catch {
      return "[value]";
    }
  }

  return String(value);
}

function statusClass(status: string): string {
  switch (status.toLowerCase()) {
    case "imported":
      return "status-imported";
    case "validated":
      return "status-validated";
    case "invalid":
    case "failed":
      return "status-failed";
    case "uploaded":
      return "status-uploaded";
    default:
      return "status-neutral";
  }
}

function readableStatus(status: string): string {
  return status.replaceAll("_", " ");
}

export default function Imports() {
  const { activeBusiness } = useAuth();
  const businessId = activeBusiness?.id;
  const membershipRole = activeBusiness?.membership_role;
  const canUpload = ["owner", "manager", "analyst"].includes(
    membershipRole ?? "",
  );

  const [datasetType, setDatasetType] = useState<DatasetType>("sales");
  const [file, setFile] = useState<File | null>(null);
  const [activeBatch, setActiveBatch] = useState<ImportBatchRead | null>(null);
  const [history, setHistory] = useState<ImportBatchSummary[]>([]);
  const [selectedDetails, setSelectedDetails] = useState<ImportBatchDetail | null>(null);

  const [uploading, setUploading] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [detailsLoading, setDetailsLoading] = useState(false);

  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  useEffect(() => {
    if (!businessId) {
      setHistory([]);
      setSelectedDetails(null);
      return;
    }

    let cancelled = false;

    async function loadHistory() {
      setHistoryLoading(true);
      setError("");

      try {
        const records = await listImports(businessId!);
        if (!cancelled) {
          setHistory(records);
        }
      } catch (loadError) {
        if (!cancelled) {
          setError(errorMessage(loadError));
        }
      } finally {
        if (!cancelled) {
          setHistoryLoading(false);
        }
      }
    }

    void loadHistory();

    return () => {
      cancelled = true;
    };
  }, [businessId]);

  async function refreshHistory() {
    if (!businessId) return;

    setHistoryLoading(true);

    try {
      const records = await listImports(businessId);
      setHistory(records);
    } catch (loadError) {
      setError(errorMessage(loadError));
    } finally {
      setHistoryLoading(false);
    }
  }

  function selectFile(nextFile: File | null) {
    setError("");
    setNotice("");
    setActiveBatch(null);
    setSelectedDetails(null);

    if (!nextFile) {
      setFile(null);
      return;
    }

    const extension = nextFile.name.split(".").pop()?.toLowerCase();

    if (!["csv", "xlsx"].includes(extension ?? "")) {
      setFile(null);
      setError("Choose a CSV or XLSX file. Excel .xls files are not supported.");
      return;
    }

    if (nextFile.size === 0) {
      setFile(null);
      setError("The selected file is empty.");
      return;
    }

    if (nextFile.size > 20 * 1024 * 1024) {
      setFile(null);
      setError("The file exceeds the 20 MB upload limit.");
      return;
    }

    setFile(nextFile);
  }

  function handleFileChange(event: ChangeEvent<HTMLInputElement>) {
    selectFile(event.target.files?.[0] ?? null);
    event.target.value = "";
  }

  function handleDrop(event: DragEvent<HTMLLabelElement>) {
    event.preventDefault();
    selectFile(event.dataTransfer.files?.[0] ?? null);
  }

  async function handleUpload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();

    if (!businessId || !file || !canUpload) return;

    setUploading(true);
    setError("");
    setNotice("");
    setActiveBatch(null);
    setSelectedDetails(null);

    try {
      const result = await uploadImport(businessId, datasetType, file);
      setActiveBatch(result);
      setNotice(
        result.can_import
          ? "Validation completed. Review the preview before importing."
          : "The file was uploaded, but validation found errors. Review the issues below.",
      );
      await refreshHistory();
    } catch (uploadError) {
      setError(errorMessage(uploadError));
    } finally {
      setUploading(false);
    }
  }

  async function handleConfirm() {
    if (!businessId || !activeBatch || !activeBatch.can_import || !canUpload) {
      return;
    }

    const confirmed = window.confirm(
      `Import ${activeBatch.valid_rows.toLocaleString("en-IN")} rows from "${activeBatch.original_filename}" into this business? This action cannot be undone.`,
    );

    if (!confirmed) return;

    setConfirming(true);
    setError("");
    setNotice("");

    try {
      const result = await confirmImport(businessId, activeBatch.id);

      setNotice(
        `Import successful: ${result.imported_rows.toLocaleString("en-IN")} rows were imported.`,
      );
      setActiveBatch(null);
      setFile(null);
      await refreshHistory();
    } catch (confirmError) {
      setError(errorMessage(confirmError));
      await refreshHistory();
    } finally {
      setConfirming(false);
    }
  }

  async function handleConfirmHistory() {
    if (
      !businessId ||
      !selectedDetails ||
      !canUpload ||
      selectedDetails.status !== "validated"
    ) {
      return;
    }

    const confirmed = window.confirm(
      `Import ${selectedDetails.valid_rows.toLocaleString("en-IN")} rows from "${selectedDetails.original_filename}" into this business? This action cannot be undone.`,
    );

    if (!confirmed) return;

    setConfirming(true);
    setError("");
    setNotice("");

    try {
      const result = await confirmImport(businessId, selectedDetails.id);

      setNotice(
        `Import successful: ${result.imported_rows.toLocaleString("en-IN")} rows were imported.`,
      );
      setSelectedDetails(null);
      await refreshHistory();
    } catch (confirmError) {
      setError(errorMessage(confirmError));
      await refreshHistory();
    } finally {
      setConfirming(false);
    }
  }

  async function handleViewDetails(batchId: string) {
    if (!businessId) return;

    setDetailsLoading(true);
    setError("");

    try {
      const details = await getImportDetails(businessId, batchId);
      setSelectedDetails(details);
    } catch (detailsError) {
      setError(errorMessage(detailsError));
    } finally {
      setDetailsLoading(false);
    }
  }

  if (!activeBusiness) {
    return (
      <section className="imports-page">
        <div className="imports-empty-state">
          Select a business to manage its data imports.
        </div>
      </section>
    );
  }

  return (
    <section className="imports-page">
      <div className="imports-heading">
        <div>
          <div className="imports-eyebrow">BUSINESS DATA MANAGEMENT</div>
          <h1>Data Imports</h1>
          <p>
            Bring your retail data into DAJIS for validation, analysis and
            business intelligence.
          </p>
        </div>

        <button
          type="button"
          className="imports-refresh-button"
          onClick={() => void refreshHistory()}
          disabled={historyLoading}
        >
          <RefreshCw size={15} className={historyLoading ? "spin" : ""} />
          Refresh history
        </button>
      </div>

      {error && (
        <div className="imports-alert imports-alert-error" role="alert">
          <AlertCircle size={18} />
          <span>{error}</span>
        </div>
      )}

      {notice && (
        <div className="imports-alert imports-alert-success" role="status">
          <CheckCircle2 size={18} />
          <span>{notice}</span>
        </div>
      )}

      <div className="imports-info-strip">
        <ShieldCheck size={18} />
        <span>
          Files are stored privately for validation. Retail records are not
          inserted until you explicitly confirm an import.
        </span>
      </div>

      {canUpload ? (
        <article className="imports-panel">
          <div className="imports-panel-heading">
            <div className="imports-panel-icon">
              <UploadCloud size={20} />
            </div>
            <div>
              <h2>Upload a dataset</h2>
              <p>Supported formats: CSV and XLSX · Maximum file size: 20 MB</p>
            </div>
          </div>

          <form onSubmit={handleUpload}>
            <div className="imports-field">
              <label htmlFor="dataset-type">Dataset type</label>
              <div className="imports-dataset-grid">
                {DATASETS.map((dataset) => (
                  <label
                    key={dataset.value}
                    className={`imports-dataset-option ${
                      datasetType === dataset.value ? "selected" : ""
                    }`}
                  >
                    <input
                      type="radio"
                      name="dataset-type"
                      value={dataset.value}
                      checked={datasetType === dataset.value}
                      onChange={() => setDatasetType(dataset.value)}
                    />
                    <span className="imports-dataset-radio" />
                    <span className="imports-dataset-copy">
                      <strong>{dataset.label}</strong>
                      <small>{dataset.description}</small>
                    </span>
                  </label>
                ))}
              </div>
            </div>

            <div className="imports-field">
              <span className="imports-field-label">Choose your file</span>
              <label
                className={`imports-dropzone ${file ? "has-file" : ""}`}
                onDragOver={(event) => event.preventDefault()}
                onDrop={handleDrop}
              >
                <input
                  type="file"
                  accept=".csv,.xlsx"
                  onChange={handleFileChange}
                  disabled={uploading}
                />

                <div className="imports-upload-icon">
                  {file ? (
                    <FileSpreadsheet size={25} />
                  ) : (
                    <UploadCloud size={25} />
                  )}
                </div>

                {file ? (
                  <>
                    <strong>{file.name}</strong>
                    <span>{formatBytes(file.size)} · Ready to upload</span>
                    <span className="imports-file-change">Choose a different file</span>
                  </>
                ) : (
                  <>
                    <strong>Drop your CSV or XLSX file here</strong>
                    <span>or click to browse files on your computer</span>
                    <small>CSV and XLSX only · Maximum 20 MB</small>
                  </>
                )}
              </label>
            </div>

            <div className="imports-form-actions">
              <button
                type="submit"
                className="imports-primary-button"
                disabled={!file || uploading}
              >
                {uploading ? (
                  <>
                    <LoaderCircle size={17} className="spin" />
                    Uploading and validating...
                  </>
                ) : (
                  <>
                    <FileSpreadsheet size={17} />
                    Upload and validate
                  </>
                )}
              </button>
              {file && (
                <button
                  type="button"
                  className="imports-secondary-button"
                  disabled={uploading}
                  onClick={() => selectFile(null)}
                >
                  Clear file
                </button>
              )}
            </div>
          </form>
        </article>
      ) : (
        <div className="imports-info-strip">
          <ShieldCheck size={18} />
          <span>
            Your role ({membershipRole}) has read-only access to import history.
            Ask a business owner or manager to upload datasets.
          </span>
        </div>
      )}

      {activeBatch && (
        <article className="imports-panel imports-result-panel">
          <div className="imports-panel-heading">
            <div className="imports-panel-icon">
              <Database size={20} />
            </div>
            <div>
              <h2>Validation results</h2>
              <p>
                {activeBatch.original_filename} ·{" "}
                {DATASETS.find((item) => item.value === activeBatch.dataset_type)?.label}
              </p>
            </div>
            <span className={`imports-status ${statusClass(activeBatch.status)}`}>
              {readableStatus(activeBatch.status)}
            </span>
          </div>

          <div className="imports-stats-grid">
            <div className="imports-stat">
              <span>Total rows</span>
              <strong>{activeBatch.total_rows.toLocaleString("en-IN")}</strong>
            </div>
            <div className="imports-stat imports-stat-good">
              <span>Valid rows</span>
              <strong>{activeBatch.valid_rows.toLocaleString("en-IN")}</strong>
            </div>
            <div className="imports-stat imports-stat-bad">
              <span>Invalid rows</span>
              <strong>{activeBatch.invalid_rows.toLocaleString("en-IN")}</strong>
            </div>
            <div className="imports-stat">
              <span>Warnings</span>
              <strong>{activeBatch.warning_count.toLocaleString("en-IN")}</strong>
            </div>
          </div>

          {activeBatch.issues.length > 0 && (
            <div className="imports-subsection">
              <div className="imports-subsection-heading">
                <h3>Validation issues</h3>
                <span>
                  {activeBatch.error_count} errors · {activeBatch.warning_count} warnings
                </span>
              </div>

              <div className="imports-issues-list">
                {activeBatch.issues.slice(0, 100).map((issue, index) => (
                  <div
                    className="imports-issue"
                    key={`${issue.issue_code}-${issue.row_number ?? "file"}-${index}`}
                  >
                    {issue.severity === "error" ? (
                      <XCircle size={16} className="issue-error-icon" />
                    ) : (
                      <AlertCircle size={16} className="issue-warning-icon" />
                    )}
                    <div>
                      <strong>{issue.message}</strong>
                      <small>
                        {issue.row_number ? `Row ${issue.row_number}` : "File-level issue"}
                        {issue.column_name ? ` · ${issue.column_name}` : ""}
                        {` · ${issue.issue_code}`}
                      </small>
                    </div>
                  </div>
                ))}
              </div>

              {activeBatch.issues.length > 100 && (
                <p className="imports-muted-note">
                  Showing the first 100 issues. The import response contains
                  {` ${activeBatch.issues.length.toLocaleString("en-IN")} `}issues.
                </p>
              )}
              {activeBatch.issues_truncated && (
                <p className="imports-muted-note">
                  The backend limited the number of issues returned in this response.
                  Review the saved batch details in import history for persisted issues.
                </p>
              )}
            </div>
          )}

          {activeBatch.preview_rows.length > 0 && (
            <div className="imports-subsection">
              <div className="imports-subsection-heading">
                <h3>Data preview</h3>
                <span>
                  First {activeBatch.preview_rows.length} rows ·{" "}
                  {activeBatch.headers.length} columns
                </span>
              </div>

              <div className="imports-table-wrap">
                <table className="imports-preview-table">
                  <thead>
                    <tr>
                      <th>Source row</th>
                      {activeBatch.headers.map((header) => (
                        <th key={header}>{header}</th>
                      ))}
                      <th>Validation</th>
                    </tr>
                  </thead>
                  <tbody>
                    {activeBatch.preview_rows.map((row) => (
                      <tr
                        key={row.source_row_number}
                        className={row.has_errors ? "preview-row-error" : ""}
                      >
                        <td>{row.source_row_number}</td>
                        {activeBatch.headers.map((header) => (
                          <td key={header}>{formatCell(row.data[header])}</td>
                        ))}
                        <td>
                          <span
                            className={`imports-row-status ${
                              row.has_errors ? "row-invalid" : "row-valid"
                            }`}
                          >
                            {row.has_errors ? "Has errors" : "Valid"}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <p className="imports-muted-note">
                This is a preview, not yet imported business data.
              </p>
            </div>
          )}

          <div className="imports-confirmation-bar">
            <div>
              {activeBatch.can_import ? (
                <>
                  <strong>Ready for confirmation</strong>
                  <span>
                    Review the preview and confirm to insert these records.
                  </span>
                </>
              ) : (
                <>
                  <strong>Import cannot be confirmed</strong>
                  <span>
                    Correct the errors in your source file and upload it again.
                  </span>
                </>
              )}
            </div>
            <button
              type="button"
              className="imports-primary-button"
              onClick={() => void handleConfirm()}
              disabled={
                !activeBatch.can_import ||
                activeBatch.status !== "validated" ||
                confirming
              }
            >
              {confirming ? (
                <>
                  <LoaderCircle size={17} className="spin" />
                  Importing...
                </>
              ) : (
                <>
                  <CheckCircle2 size={17} />
                  Confirm import
                </>
              )}
            </button>
          </div>
        </article>
      )}

      <article className="imports-panel">
        <div className="imports-panel-heading imports-history-heading">
          <div className="imports-panel-icon">
            <Clock3 size={20} />
          </div>
          <div>
            <h2>Import history</h2>
            <p>Previously uploaded datasets for {activeBusiness.name}</p>
          </div>
          <span className="imports-history-count">
            {history.length} {history.length === 1 ? "record" : "records"}
          </span>
        </div>

        {historyLoading ? (
          <div className="imports-loading">
            <LoaderCircle size={20} className="spin" />
            Loading import history...
          </div>
        ) : history.length === 0 ? (
          <div className="imports-empty-state">
            <FileText size={27} />
            <strong>No imports yet</strong>
            <span>Uploaded datasets will appear here.</span>
          </div>
        ) : (
          <div className="imports-history-table-wrap">
            <table className="imports-history-table">
              <thead>
                <tr>
                  <th>Dataset</th>
                  <th>File</th>
                  <th>Rows</th>
                  <th>Status</th>
                  <th>Uploaded</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {history.map((item) => (
                  <tr key={item.id}>
                    <td>
                      <strong className="imports-dataset-name">
                        {DATASETS.find((dataset) => dataset.value === item.dataset_type)?.label ??
                          item.dataset_type}
                      </strong>
                    </td>
                    <td className="imports-filename-cell">
                      <FileSpreadsheet size={15} />
                      <span title={item.original_filename}>{item.original_filename}</span>
                    </td>
                    <td>{item.total_rows.toLocaleString("en-IN")}</td>
                    <td>
                      <span className={`imports-status ${statusClass(item.status)}`}>
                        {readableStatus(item.status)}
                      </span>
                    </td>
                    <td>{formatDate(item.created_at)}</td>
                    <td>
                      <button
                        type="button"
                        className="imports-view-button"
                        onClick={() => void handleViewDetails(item.id)}
                        aria-label={`View details for ${item.original_filename}`}
                      >
                        View <ChevronRight size={15} />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </article>

      {selectedDetails && (
        <article className="imports-panel imports-details-panel">
          <div className="imports-panel-heading">
            <div className="imports-panel-icon">
              <FileText size={20} />
            </div>
            <div>
              <h2>Import details</h2>
              <p>{selectedDetails.original_filename}</p>
            </div>
            {canUpload && selectedDetails.status === "validated" && (
              <button
                type="button"
                className="imports-primary-button"
                onClick={() => void handleConfirmHistory()}
                disabled={confirming}
              >
                {confirming ? "Importing..." : "Confirm pending import"}
              </button>
            )}
            <button
              type="button"
              className="imports-secondary-button"
              onClick={() => setSelectedDetails(null)}
            >
              Close
            </button>
          </div>

          {detailsLoading ? (
            <div className="imports-loading">
              <LoaderCircle size={20} className="spin" />
              Loading details...
            </div>
          ) : (
            <>
              <div className="imports-detail-grid">
                <div><span>Dataset</span><strong>{selectedDetails.dataset_type}</strong></div>
                <div><span>Status</span><strong>{readableStatus(selectedDetails.status)}</strong></div>
                <div><span>Total rows</span><strong>{selectedDetails.total_rows}</strong></div>
                <div><span>Valid rows</span><strong>{selectedDetails.valid_rows}</strong></div>
                <div><span>Invalid rows</span><strong>{selectedDetails.invalid_rows}</strong></div>
                <div><span>Uploaded</span><strong>{formatDate(selectedDetails.created_at)}</strong></div>
                <div><span>Imported</span><strong>{formatDate(selectedDetails.imported_at)}</strong></div>
                <div><span>File size</span><strong>{formatBytes(selectedDetails.file_size_bytes)}</strong></div>
              </div>

              <div className="imports-subsection">
                <div className="imports-subsection-heading">
                  <h3>Saved validation issues</h3>
                  <span>
                    {selectedDetails.error_count} errors · {selectedDetails.warning_count} warnings
                  </span>
                </div>

                {selectedDetails.issues.length === 0 ? (
                  <p className="imports-muted-note">No saved validation issues for this batch.</p>
                ) : (
                  <div className="imports-issues-list">
                    {selectedDetails.issues.slice(0, 100).map((issue, index) => (
                      <div
                        className="imports-issue"
                        key={`${issue.issue_code}-${issue.row_number ?? "file"}-${index}`}
                      >
                        {issue.severity === "error" ? (
                          <XCircle size={16} className="issue-error-icon" />
                        ) : (
                          <AlertCircle size={16} className="issue-warning-icon" />
                        )}
                        <div>
                          <strong>{issue.message}</strong>
                          <small>
                            {issue.row_number ? `Row ${issue.row_number}` : "File-level issue"}
                            {issue.column_name ? ` · ${issue.column_name}` : ""}
                            {` · ${issue.issue_code}`}
                          </small>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </>
          )}
        </article>
      )}
    </section>
  );
}
