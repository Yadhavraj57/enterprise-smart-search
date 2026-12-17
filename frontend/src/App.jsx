import { useEffect, useMemo, useState, useCallback, useRef } from "react";
import axios from "axios";
import {
  Search,
  Shield,
  ShieldAlert,
  FileText,
  Download,
  UploadCloud,
  History,
  LogOut,
  Sun,
  Moon,
  Clock,
  Mail,
  KeyRound,
  Eye,
  EyeOff,
  UserPlus,
  UserMinus,
  Building2,
  Loader2,
  Sparkles,
  BookOpen,
  X,
  Lock,
  CheckCircle2,
  RotateCcw,
  Crown,
} from "lucide-react";
import "./App.css";

const API_BASE = "http://127.0.0.1:8002";
const SESSION_DURATION_MS = 25 * 60 * 1000;
const SESSION_KEY = "smart_search_session_v1";

const SAMPLE_QUERIES = [
  "Which agreements contain data-retention terms and what are the periods?",
  "What are the payment terms and late payment interest rates?",
  "When can Stemline terminate an agreement for convenience or temperature excursion?",
  "What audit rights and notice periods apply to our vendors?",
];

function loadSession() {
  try {
    const raw = sessionStorage.getItem(SESSION_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw);
    if (!parsed?.email || !parsed?.sessionToken || !parsed?.expiresAt) {
      sessionStorage.removeItem(SESSION_KEY);
      return null;
    }
    if (Date.now() >= parsed.expiresAt) {
      sessionStorage.removeItem(SESSION_KEY);
      return { expired: true };
    }
    return parsed;
  } catch {
    return null;
  }
}

function formatTimer(ms) {
  const totalSec = Math.max(0, Math.floor(ms / 1000));
  const mins = Math.floor(totalSec / 60);
  const secs = totalSec % 60;
  return `${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;
}

export default function App() {
  const [darkMode, setDarkMode] = useState(() => {
    try {
      return localStorage.getItem("smart_search_dark_mode") === "true";
    } catch {
      return true;
    }
  });

  useEffect(() => {
    try {
      localStorage.setItem("smart_search_dark_mode", String(darkMode));
    } catch {
      // ignore
    }
  }, [darkMode]);

  const initSess = useMemo(() => loadSession(), []);

  // Auth Session State
  const [email, setEmail] = useState(initSess && !initSess.expired ? initSess.email : "");
  const [token, setToken] = useState(initSess && !initSess.expired ? initSess.sessionToken : "");
  const [user, setUser] = useState(initSess && !initSess.expired ? initSess.user : null);
  const [bootId, setBootId] = useState(initSess && !initSess.expired ? initSess.bootId || "" : "");
  const [expiresAt, setExpiresAt] = useState(initSess && !initSess.expired ? initSess.expiresAt : null);
  const [remainingMs, setRemainingMs] = useState(
    initSess && !initSess.expired ? Math.max(0, initSess.expiresAt - Date.now()) : 0
  );

  // Login / Register Form State
  const [authMode, setAuthMode] = useState("login");
  const [loginEmail, setLoginEmail] = useState("");
  const [loginPassword, setLoginPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [fullName, setFullName] = useState("");
  const [department, setDepartment] = useState("");
  const [showPwd, setShowPwd] = useState(false);
  const [authLoading, setAuthLoading] = useState(false);
  const [authError, setAuthError] = useState(
    initSess?.expired ? "Your 25-minute session expired. Please sign in again." : ""
  );

  // Repository & Facet Filters
  const [contracts, setContracts] = useState([]);
  const [filterOptions, setFilterOptions] = useState({
    contract_types: [],
    counterparties: [],
    effective_years: [],
    security_tiers: ["Standard"],
  });
  const [contractType, setContractType] = useState("ALL");
  const [counterparty, setCounterparty] = useState("ALL");
  const [effectiveYear, setEffectiveYear] = useState("ALL");
  const [securityTier, setSecurityTier] = useState("ALL");

  // Search & Answer State
  const [query, setQuery] = useState("");
  const [searching, setSearching] = useState(false);
  const [searchResult, setSearchResult] = useState(null);
  const [searchError, setSearchError] = useState("");
  const [exporting, setExporting] = useState(false);

  // Split-Screen Document Previewer State
  const [activeCitationIdx, setActiveCitationIdx] = useState(null);
  const [previewDoc, setPreviewDoc] = useState(null);
  const [previewLoading, setPreviewLoading] = useState(false);
  const [highlightSection, setHighlightSection] = useState("");
  const clauseRefs = useRef({});

  // Modals: Upload Contract (Admin/Super Admin), Audit Logs, Super Admin Role Management
  const [showUploadModal, setShowUploadModal] = useState(false);
  const [uploadForm, setUploadForm] = useState({
    doc_id: "",
    title: "",
    contract_type: "MSA",
    counterparty: "",
    effective_year: "2025",
    access_level: "Standard",
    file: null,
  });
  const [uploading, setUploading] = useState(false);
  const [uploadMsg, setUploadMsg] = useState("");

  const [showAuditModal, setShowAuditModal] = useState(false);
  const [auditLogs, setAuditLogs] = useState([]);

  const [showAdminMgmtModal, setShowAdminMgmtModal] = useState(false);
  const [directoryUsers, setDirectoryUsers] = useState([]);
  const [adminMgmtMsg, setAdminMgmtMsg] = useState("");
  const [adminMgmtErr, setAdminMgmtErr] = useState("");
  const [adminActionBusy, setAdminActionBusy] = useState(false);
  const [newAdminForm, setNewAdminForm] = useState({
    full_name: "",
    department: "",
    email: "",
    password: "",
  });

  const authHeaders = useMemo(() => {
    if (!email || !token) return {};
    return {
      "X-User-Email": email,
      "X-Session-Token": token,
    };
  }, [email, token]);

  const performLogout = useCallback((reason = "") => {
    try {
      sessionStorage.removeItem(SESSION_KEY);
    } catch {
      // ignore
    }
    setEmail("");
    setToken("");
    setUser(null);
    setBootId("");
    setExpiresAt(null);
    setRemainingMs(0);
    setContracts([]);
    setSearchResult(null);
    setPreviewDoc(null);
    setActiveCitationIdx(null);
    setHighlightSection("");
    setShowUploadModal(false);
    setShowAuditModal(false);
    setShowAdminMgmtModal(false);
    setDirectoryUsers([]);
    setAuthError(reason);
  }, []);

  // Global 401 handler
  useEffect(() => {
    const id = axios.interceptors.response.use(
      (res) => res,
      (err) => {
        const status = err.response?.status;
        const url = err.config?.url || "";
        const isAuth = url.includes("/api/auth/");
        if (email && status === 401 && !isAuth) {
          performLogout(err.response?.data?.detail || "Session expired. Please sign in again.");
        }
        return Promise.reject(err);
      }
    );
    return () => axios.interceptors.response.eject(id);
  }, [email, performLogout]);

  // 25-minute countdown
  useEffect(() => {
    if (!email || !expiresAt) return;
    const tick = () => {
      const left = expiresAt - Date.now();
      if (left <= 0) {
        performLogout("Your 25-minute session expired. Please sign in again.");
      } else {
        setRemainingMs(left);
      }
    };
    tick();
    const id = setInterval(tick, 1000);
    return () => clearInterval(id);
  }, [email, expiresAt, performLogout]);

  // Load full contract into Document Previewer
  const loadDocumentPreview = useCallback(
    async (docIdToLoad, sectionToHighlight = "", citIndex = null) => {
      if (!docIdToLoad || !email || !token) return;
      setActiveCitationIdx(citIndex);
      setHighlightSection(sectionToHighlight || "");

      if (previewDoc?.doc_id === docIdToLoad) {
        if (sectionToHighlight) {
          setTimeout(() => {
            clauseRefs.current[sectionToHighlight]?.scrollIntoView({
              behavior: "smooth",
              block: "center",
            });
          }, 60);
        }
        return;
      }

      setPreviewLoading(true);
      try {
        const res = await axios.get(`${API_BASE}/api/contracts/${encodeURIComponent(docIdToLoad)}`, {
          headers: { "X-User-Email": email, "X-Session-Token": token },
        });
        setPreviewDoc(res.data.contract || null);
        if (sectionToHighlight) {
          setTimeout(() => {
            clauseRefs.current[sectionToHighlight]?.scrollIntoView({
              behavior: "smooth",
              block: "center",
            });
          }, 120);
        }
      } catch (err) {
        if (err.response?.status === 403) {
          alert(err.response.data?.detail || "Access Denied to this contract.");
        }
      } finally {
        setPreviewLoading(false);
      }
    },
    [email, token, previewDoc]
  );

  // Sync accessible contracts on load
  useEffect(() => {
    if (!email || !token) return;
    axios
      .get(`${API_BASE}/api/contracts`, { headers: authHeaders })
      .then((res) => {
        if (bootId && res.data?.boot_id && res.data.boot_id !== bootId) {
          performLogout("Backend server restarted. Please sign in again.");
          return;
        }
        const docs = res.data.contracts || [];
        setContracts(docs);
        if (res.data.filter_options) setFilterOptions(res.data.filter_options);
        if (res.data.user) setUser(res.data.user);
        if (!previewDoc && docs.length > 0) {
          loadDocumentPreview(docs[0].doc_id, "", null);
        }
      })
      .catch(() => {});
  }, [email, token, authHeaders, bootId, performLogout, previewDoc, loadDocumentPreview]);

  const handleAuthSubmit = async (e) => {
    e.preventDefault();
    const cleanEmail = loginEmail.trim().toLowerCase();
    if (!cleanEmail || !loginPassword) {
      setAuthError("Email and password are required.");
      return;
    }
    if (authMode === "register" && loginPassword !== confirmPassword) {
      setAuthError("Passwords do not match.");
      return;
    }

    setAuthLoading(true);
    setAuthError("");
    const exp = Date.now() + SESSION_DURATION_MS;
    try {
      const url = authMode === "register" ? `${API_BASE}/api/auth/register` : `${API_BASE}/api/auth/login`;
      const payload =
        authMode === "register"
          ? { email: cleanEmail, password: loginPassword, full_name: fullName, department }
          : { email: cleanEmail, password: loginPassword };

      const res = await axios.post(url, payload);
      const sess = {
        email: cleanEmail,
        sessionToken: res.data.session_token,
        user: res.data.user,
        bootId: res.data.boot_id || "",
        expiresAt: exp,
      };
      sessionStorage.setItem(SESSION_KEY, JSON.stringify(sess));

      setEmail(cleanEmail);
      setToken(sess.sessionToken);
      setUser(sess.user);
      setBootId(sess.bootId);
      setExpiresAt(exp);
      setRemainingMs(SESSION_DURATION_MS);
      setContracts(res.data.contracts || []);
      if (res.data.filter_options) setFilterOptions(res.data.filter_options);
      setLoginPassword("");
      setConfirmPassword("");
    } catch (err) {
      setAuthError(
        err.response?.data?.detail || "Unable to connect to Smart Search API at http://127.0.0.1:8002."
      );
    } finally {
      setAuthLoading(false);
    }
  };

  const executeSearch = async (overrideQuery = null) => {
    const qText = (overrideQuery !== null ? overrideQuery : query).trim();
    if (!qText) return;
    if (overrideQuery !== null) setQuery(qText);

    setSearching(true);
    setSearchError("");
    try {
      const res = await axios.post(
        `${API_BASE}/api/search`,
        {
          query: qText,
          contract_type: contractType,
          counterparty,
          effective_year: effectiveYear === "ALL" ? null : Number(effectiveYear),
          security_tier: securityTier,
          top_k: 6,
        },
        { headers: authHeaders }
      );
      setSearchResult(res.data);

      const firstCit = res.data?.citations?.[0];
      if (firstCit) {
        loadDocumentPreview(firstCit.doc_id, firstCit.section_number, firstCit.citation_index);
      }
    } catch (err) {
      setSearchError(err.response?.data?.detail || err.message || "Search failed.");
    } finally {
      setSearching(false);
    }
  };

  const handleExportBrief = async () => {
    if (!searchResult) return;
    setExporting(true);
    try {
      const res = await axios.post(
        `${API_BASE}/api/search/export-brief`,
        {
          query: searchResult.query,
          answer: searchResult.answer,
          citations: searchResult.citations || [],
          applied_filters: searchResult.applied_filters || {},
          accessible_count: searchResult.accessible_contract_count || contracts.length,
        },
        { headers: authHeaders, responseType: "blob" }
      );
      const url = window.URL.createObjectURL(
        new Blob([res.data], {
          type: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        })
      );
      const a = document.createElement("a");
      a.href = url;
      a.setAttribute("download", "Smart_Search_Research_Brief.docx");
      document.body.appendChild(a);
      a.click();
      a.remove();
      window.URL.revokeObjectURL(url);
    } catch (err) {
      alert("Could not export Research Brief: " + (err.message || "Unknown error"));
    } finally {
      setExporting(false);
    }
  };

  const handleUploadContract = async (e) => {
    e.preventDefault();
    if (!uploadForm.file || !uploadForm.doc_id.trim()) {
      setUploadMsg("Contract ID and file (.docx or .pdf) are required.");
      return;
    }
    setUploading(true);
    setUploadMsg("");
    try {
      const fd = new FormData();
      fd.append("doc_id", uploadForm.doc_id.trim());
      fd.append("title", uploadForm.title.trim() || uploadForm.doc_id.trim());
      fd.append("contract_type", uploadForm.contract_type);
      fd.append("counterparty", uploadForm.counterparty.trim());
      fd.append("effective_year", uploadForm.effective_year);
      fd.append("access_level", uploadForm.access_level);
      fd.append("contract_file", uploadForm.file);

      const res = await axios.post(`${API_BASE}/api/contracts/upload`, fd, {
        headers: authHeaders,
      });
      setContracts(res.data.contracts || []);
      if (res.data.filter_options) setFilterOptions(res.data.filter_options);
      setUploadMsg(`Indexed ${res.data.indexed_chunks} clause(s) for ${res.data.contract.doc_id}!`);
      setUploadForm({
        doc_id: "",
        title: "",
        contract_type: "MSA",
        counterparty: "",
        effective_year: "2025",
        access_level: "Standard",
        file: null,
      });
    } catch (err) {
      setUploadMsg("Upload failed: " + (err.response?.data?.detail || err.message));
    } finally {
      setUploading(false);
    }
  };

  const openAuditHistory = async () => {
    setShowAuditModal(true);
    try {
      const res = await axios.get(`${API_BASE}/api/search/audit-logs`, { headers: authHeaders });
      setAuditLogs(res.data.logs || []);
    } catch {
      setAuditLogs([]);
    }
  };

  const openAdminMgmtModal = async () => {
    setAdminMgmtMsg("");
    setAdminMgmtErr("");
    setShowAdminMgmtModal(true);
    try {
      const res = await axios.get(`${API_BASE}/api/super-admin/users`, { headers: authHeaders });
      setDirectoryUsers(res.data.users || []);
    } catch (err) {
      setAdminMgmtErr(err.response?.data?.detail || "Could not load user directory.");
    }
  };

  const handlePromoteUser = async (targetEmail) => {
    setAdminActionBusy(true);
    setAdminMgmtMsg("");
    setAdminMgmtErr("");
    try {
      const res = await axios.post(
        `${API_BASE}/api/super-admin/admins/promote`,
        { email: targetEmail },
        { headers: authHeaders }
      );
      setDirectoryUsers(res.data.users || []);
      setAdminMgmtMsg(`Promoted ${targetEmail} to Admin Group.`);
    } catch (err) {
      setAdminMgmtErr(err.response?.data?.detail || "Promotion failed.");
    } finally {
      setAdminActionBusy(false);
    }
  };

  const handleDemoteAdmin = async (targetEmail) => {
    setAdminActionBusy(true);
    setAdminMgmtMsg("");
    setAdminMgmtErr("");
    try {
      const res = await axios.post(
        `${API_BASE}/api/super-admin/admins/demote`,
        { email: targetEmail },
        { headers: authHeaders }
      );
      setDirectoryUsers(res.data.users || []);
      setAdminMgmtMsg(`Removed ${targetEmail} from Admin Group (now Common Login).`);
    } catch (err) {
      setAdminMgmtErr(err.response?.data?.detail || "Demotion failed.");
    } finally {
      setAdminActionBusy(false);
    }
  };

  const handleCreateAdmin = async (e) => {
    e.preventDefault();
    setAdminActionBusy(true);
    setAdminMgmtMsg("");
    setAdminMgmtErr("");
    try {
      const res = await axios.post(
        `${API_BASE}/api/super-admin/admins/create`,
        newAdminForm,
        { headers: authHeaders }
      );
      setDirectoryUsers(res.data.users || []);
      setAdminMgmtMsg(`Created new Admin account: ${res.data.user.email}`);
      setNewAdminForm({ full_name: "", department: "", email: "", password: "" });
    } catch (err) {
      setAdminMgmtErr(err.response?.data?.detail || "Could not create admin.");
    } finally {
      setAdminActionBusy(false);
    }
  };

  const renderCitedAnswer = (text, citations) => {
    if (!text) return null;
    const parts = text.split(/(\[\d+\])/g);
    return parts.map((part, i) => {
      const m = part.match(/^\[(\d+)\]$/);
      if (m) {
        const idx = Number(m[1]);
        const target = (citations || []).find((c) => c.citation_index === idx);
        if (target) {
          return (
            <button
              key={i}
              type="button"
              className="inline-cit-btn"
              title={`Inspect ${target.doc_id} Section ${target.section_number}`}
              onClick={() =>
                loadDocumentPreview(target.doc_id, target.section_number, target.citation_index)
              }
            >
              [{idx}]
            </button>
          );
        }
      }
      return <span key={i}>{part}</span>;
    });
  };

  const ThemeBtn = () => (
    <button type="button" className="utility-btn" onClick={() => setDarkMode((p) => !p)}>
      {darkMode ? <Sun size={14} style={{ color: "#fbbf24" }} /> : <Moon size={14} style={{ color: "#4f46e5" }} />}
      <span>{darkMode ? "Light" : "Dark"}</span>
    </button>
  );

  if (!user || !token) {
    return (
      <div className={`login-shell ${darkMode ? "dark-theme" : ""}`}>
        <div className="login-card">
          <div className="login-header">
            <div className="login-brand">
              <div className="brand-icon">
                <Search size={19} />
              </div>
              <div>
                <div className="login-eyebrow">POC 2 • Idea 4</div>
                <h1>Enterprise Smart Search</h1>
              </div>
            </div>
            <ThemeBtn />
          </div>

          <div className="auth-tabs">
            <button
              type="button"
              className={`auth-tab ${authMode === "login" ? "active" : ""}`}
              onClick={() => {
                setAuthMode("login");
                setAuthError("");
              }}
            >
              Sign In
            </button>
            <button
              type="button"
              className={`auth-tab ${authMode === "register" ? "active" : ""}`}
              onClick={() => {
                setAuthMode("register");
                setAuthError("");
              }}
            >
              Create Account
            </button>
          </div>

          <h2>{authMode === "login" ? "Sign in to Contract Search" : "Create workspace account"}</h2>
          <p className="login-subtext">
            Uses your shared Supabase credentials. Super Admins manage admin access and view all tiers; Admin Group members access Standard, Confidential &amp; Restricted contracts; Common Login users access Standard contracts only.
          </p>

          {authError && (
            <div className="login-error">
              <ShieldAlert size={16} style={{ flexShrink: 0 }} />
              <span>{authError}</span>
            </div>
          )}

          <form onSubmit={handleAuthSubmit} className="login-form">
            {authMode === "register" && (
              <>
                <div>
                  <label className="field-label">Full Name</label>
                  <div className="input-wrap">
                    <UserPlus size={15} className="input-icon" />
                    <input
                      type="text"
                      className="text-input"
                      value={fullName}
                      onChange={(e) => setFullName(e.target.value)}
                      required
                    />
                  </div>
                </div>
                <div>
                  <label className="field-label">Department</label>
                  <div className="input-wrap">
                    <Building2 size={15} className="input-icon" />
                    <input
                      type="text"
                      className="text-input"
                      value={department}
                      onChange={(e) => setDepartment(e.target.value)}
                    />
                  </div>
                </div>
              </>
            )}

            <div>
              <label className="field-label">Email Address</label>
              <div className="input-wrap">
                <Mail size={15} className="input-icon" />
                <input
                  type="email"
                  className="text-input"
                  value={loginEmail}
                  onChange={(e) => setLoginEmail(e.target.value)}
                  required
                />
              </div>
            </div>

            <div>
              <label className="field-label">Password</label>
              <div className="input-wrap">
                <KeyRound size={15} className="input-icon" />
                <input
                  type={showPwd ? "text" : "password"}
                  className="text-input"
                  value={loginPassword}
                  onChange={(e) => setLoginPassword(e.target.value)}
                  required
                />
                <button type="button" className="pwd-toggle" onClick={() => setShowPwd((p) => !p)}>
                  {showPwd ? <EyeOff size={15} /> : <Eye size={15} />}
                </button>
              </div>
            </div>

            {authMode === "register" && (
              <div>
                <label className="field-label">Confirm Password</label>
                <div className="input-wrap">
                  <KeyRound size={15} className="input-icon" />
                  <input
                    type={showPwd ? "text" : "password"}
                    className="text-input"
                    value={confirmPassword}
                    onChange={(e) => setConfirmPassword(e.target.value)}
                    required
                  />
                </div>
              </div>
            )}

            <button type="submit" className="primary-btn" disabled={authLoading}>
              {authLoading ? <Loader2 size={15} className="spin" /> : <Shield size={15} />}
              <span>{authMode === "login" ? "Sign In" : "Create Account & Sign In"}</span>
            </button>
          </form>

          <div className="login-footer">
            <span>Pre-Retrieval RBAC Filter</span>
            <span>Port 8002 API</span>
          </div>
        </div>
      </div>
    );
  }

  const isLowTime = remainingMs <= 3 * 60 * 1000;

  return (
    <div className={`ss-shell ${darkMode ? "dark-theme" : ""}`}>
      <header className="ss-topbar">
        <div className="ss-brand-group">
          <div className="brand-icon">
            <Search size={19} />
          </div>
          <div>
            <h1>Contract Intelligence Platform — Smart Search</h1>
            <p className="ss-subtitle">
              Signed in as <strong>{user.full_name}</strong> ({user.email})
            </p>
          </div>
        </div>

        <div className="ss-topbar-actions">
          <div
            className={`perm-badge ${
              user.is_super_admin ? "super-admin" : user.is_admin ? "admin" : "common"
            }`}
            title={`Allowed clearance tiers: ${(user.allowed_access_levels || []).join(", ")}`}
          >
            {user.is_super_admin ? (
              <Crown size={14} />
            ) : user.is_admin ? (
              <Shield size={14} />
            ) : (
              <Lock size={14} />
            )}
            <span>
              {user.role_label} — {contracts.length} contract{contracts.length === 1 ? "" : "s"} accessible
            </span>
          </div>

          {user.can_manage_admins && (
            <button type="button" className="utility-btn" onClick={openAdminMgmtModal}>
              <Crown size={14} style={{ color: "var(--accent-amber)" }} />
              <span>Manage Admins</span>
            </button>
          )}

          {user.can_upload_contracts && (
            <button
              type="button"
              className="utility-btn"
              onClick={() => {
                setUploadMsg("");
                setShowUploadModal(true);
              }}
            >
              <UploadCloud size={14} />
              <span>Upload Contract</span>
            </button>
          )}

          <button type="button" className="utility-btn" onClick={openAuditHistory}>
            <History size={14} />
            <span>Audit Logs</span>
          </button>

          <div className={`session-pill ${isLowTime ? "low-time" : ""}`}>
            <Clock size={13} />
            <span>{formatTimer(remainingMs)}</span>
          </div>

          <ThemeBtn />

          <button type="button" className="utility-btn" onClick={() => performLogout("")}>
            <LogOut size={14} />
            <span>Sign Out</span>
          </button>
        </div>
      </header>

      <section className="ss-search-hero">
        <form
          className="search-bar-form"
          onSubmit={(e) => {
            e.preventDefault();
            executeSearch();
          }}
        >
          <div className="search-input-box">
            <Search size={18} style={{ color: "var(--accent-indigo)", flexShrink: 0 }} />
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Ask in natural language (e.g., Which agreements contain data-retention terms and what are the periods?)"
            />
          </div>
          <button type="submit" className="primary-btn" disabled={searching || !query.trim()}>
            {searching ? <Loader2 size={16} className="spin" /> : <Sparkles size={16} />}
            <span>{searching ? "Searching..." : "Smart Search"}</span>
          </button>
        </form>

        <div className="filters-row">
          <select
            className="filter-select"
            value={contractType}
            onChange={(e) => setContractType(e.target.value)}
          >
            <option value="ALL">Contract Type: All</option>
            {(filterOptions.contract_types || []).map((t) => (
              <option key={t} value={t}>
                Type: {t}
              </option>
            ))}
          </select>

          <select
            className="filter-select"
            value={counterparty}
            onChange={(e) => setCounterparty(e.target.value)}
          >
            <option value="ALL">Counterparty: All</option>
            {(filterOptions.counterparties || []).map((cp) => (
              <option key={cp} value={cp}>
                {cp}
              </option>
            ))}
          </select>

          <select
            className="filter-select"
            value={effectiveYear}
            onChange={(e) => setEffectiveYear(e.target.value)}
          >
            <option value="ALL">Effective Year: All</option>
            {(filterOptions.effective_years || []).map((yr) => (
              <option key={yr} value={yr}>
                Year: {yr}
              </option>
            ))}
          </select>

          <select
            className="filter-select"
            value={securityTier}
            onChange={(e) => setSecurityTier(e.target.value)}
          >
            <option value="ALL">Access Tier: All Permitted</option>
            {(filterOptions.security_tiers || []).map((tier) => (
              <option key={tier} value={tier}>
                Tier: {tier}
              </option>
            ))}
          </select>

          {(contractType !== "ALL" ||
            counterparty !== "ALL" ||
            effectiveYear !== "ALL" ||
            securityTier !== "ALL") && (
            <button
              type="button"
              className="utility-btn"
              onClick={() => {
                setContractType("ALL");
                setCounterparty("ALL");
                setEffectiveYear("ALL");
                setSecurityTier("ALL");
              }}
            >
              <RotateCcw size={13} />
              <span>Reset</span>
            </button>
          )}
        </div>

        <div className="quick-queries">
          <span style={{ fontSize: "11.5px", color: "var(--text-muted)", fontWeight: 600 }}>
            Try asking:
          </span>
          {SAMPLE_QUERIES.map((sq, idx) => (
            <button
              key={idx}
              type="button"
              className="quick-chip"
              onClick={() => executeSearch(sq)}
            >
              {sq}
            </button>
          ))}
        </div>
      </section>

      <main className="ss-workspace">
        <div>
          {searchError && (
            <div className="login-error" style={{ marginBottom: "14px" }}>
              <ShieldAlert size={16} />
              <span>{searchError}</span>
            </div>
          )}

          {!searchResult ? (
            <div className="panel-card empty-card">
              <Sparkles size={34} style={{ color: "var(--accent-indigo)", margin: "0 auto" }} />
              <h3>Permission-Aware Enterprise Contract Discovery</h3>
              <p>
                Ask a natural-language question above or click a sample query. ChromaDB enforces your{" "}
                <strong>{user.role_label}</strong> clearance filter (
                <strong>{(user.allowed_access_levels || []).join(", ")}</strong>) before retrieval so restricted contracts are excluded for unauthorized users.
              </p>
            </div>
          ) : (
            <>
              <div className="panel-card">
                <div className="panel-header">
                  <h2>
                    <Sparkles size={16} style={{ color: "var(--accent-indigo)" }} />
                    <span>Synthesized Answer</span>
                  </h2>
                  <span style={{ fontSize: "11.5px", color: "var(--text-muted)", fontWeight: 600 }}>
                    Engine: {(searchResult.provider_used || "rag").toUpperCase()} •{" "}
                    {(searchResult.citations || []).length} source clause(s)
                  </span>
                </div>

                <div className="answer-body">
                  {renderCitedAnswer(searchResult.answer, searchResult.citations)}
                </div>

                <div className="answer-footer">
                  <span>
                    AI-assisted discovery grounded in permitted sources — verify source wording for legal interpretation.
                  </span>
                  <button
                    type="button"
                    className="primary-btn"
                    style={{ padding: "7px 13px", fontSize: "12px" }}
                    disabled={exporting}
                    onClick={handleExportBrief}
                  >
                    {exporting ? <Loader2 size={14} className="spin" /> : <Download size={14} />}
                    <span>{exporting ? "Exporting..." : "Export Brief (.docx)"}</span>
                  </button>
                </div>
              </div>

              <div className="evidence-list">
                <div
                  style={{
                    fontSize: "12px",
                    fontWeight: 700,
                    textTransform: "uppercase",
                    letterSpacing: "0.05em",
                    color: "var(--text-muted)",
                    marginTop: "4px",
                  }}
                >
                  Cited Evidence ({(searchResult.citations || []).length})
                </div>

                {(searchResult.citations || []).map((cit) => {
                  const isActive = activeCitationIdx === cit.citation_index;
                  const tierClass = (cit.access_level || "Standard").toLowerCase();
                  return (
                    <div
                      key={`${cit.doc_id}-${cit.section_number}-${cit.citation_index}`}
                      className={`evidence-card ${isActive ? "active" : ""}`}
                    >
                      <div className="ev-top">
                        <div className="ev-title-row">
                          <span className="cit-pill">[{cit.citation_index}]</span>
                          <strong style={{ fontSize: "13.5px" }}>
                            {cit.file_name} — Section {cit.section_number}
                          </strong>
                          <span className={`tier-pill ${tierClass}`}>{cit.access_level}</span>
                        </div>
                        <span className="score-tag">
                          Relevance: {Math.round((cit.hybrid_score || 0) * 100)}%
                        </span>
                      </div>

                      <div className="ev-meta">
                        {cit.doc_id} • {cit.counterparty} • {cit.section_title} • Page {cit.page}
                      </div>

                      <blockquote className="ev-quote">{cit.text}</blockquote>

                      <div className="ev-actions">
                        <button
                          type="button"
                          className="utility-btn"
                          onClick={() =>
                            loadDocumentPreview(cit.doc_id, cit.section_number, cit.citation_index)
                          }
                        >
                          <BookOpen size={14} />
                          <span>View in Document</span>
                        </button>
                        <span className="score-tag">
                          Vector: {Math.round((cit.vector_score || 0) * 100)}% | Keyword:{" "}
                          {Math.round((cit.keyword_score || 0) * 100)}%
                        </span>
                      </div>
                    </div>
                  );
                })}
              </div>
            </>
          )}
        </div>

        <aside className="panel-card preview-sticky">
          <div className="panel-header">
            <h3>
              <FileText size={16} style={{ color: "var(--accent-blue)" }} />
              <span>{previewDoc ? previewDoc.file_name : "Document Previewer"}</span>
            </h3>

            <select
              className="filter-select"
              style={{ maxWidth: "200px" }}
              value={previewDoc?.doc_id || ""}
              onChange={(e) => {
                if (e.target.value) loadDocumentPreview(e.target.value, "", null);
              }}
            >
              {contracts.map((c) => (
                <option key={c.doc_id} value={c.doc_id}>
                  {c.doc_id} [{c.access_level}]
                </option>
              ))}
            </select>
          </div>

          <div className="doc-preview-body">
            {previewLoading ? (
              <div style={{ textAlign: "center", padding: "36px", color: "var(--text-muted)" }}>
                <Loader2 size={22} className="spin" />
                <div style={{ marginTop: "8px", fontSize: "12.5px" }}>Loading source contract...</div>
              </div>
            ) : !previewDoc ? (
              <div style={{ textAlign: "center", padding: "32px", color: "var(--text-muted)", fontSize: "12.5px" }}>
                Select an accessible contract or click <strong>View in Document</strong> on any cited evidence card.
              </div>
            ) : (
              <>
                <div className="doc-banner-meta">
                  <div style={{ fontWeight: 700, color: "var(--text-primary)", marginBottom: "2px" }}>
                    {previewDoc.title}
                  </div>
                  <div>
                    ID: <strong>{previewDoc.doc_id}</strong> • Counterparty:{" "}
                    <strong>{previewDoc.counterparty}</strong> • Year: {previewDoc.effective_year} •
                    Clearance:{" "}
                    <span
                      className={`tier-pill ${(previewDoc.access_level || "Standard").toLowerCase()}`}
                    >
                      {previewDoc.access_level}
                    </span>
                  </div>
                </div>

                {(previewDoc.parsed_clauses || []).map((cl) => {
                  const isHighlighted =
                    highlightSection &&
                    String(cl.section_number) === String(highlightSection);

                  return (
                    <div
                      key={cl.section_number}
                      ref={(el) => {
                        clauseRefs.current[cl.section_number] = el;
                      }}
                      className={`preview-clause ${isHighlighted ? "highlighted" : ""}`}
                    >
                      <div className="preview-clause-head">
                        <span className="preview-clause-title">
                          Section {cl.section_number} — {cl.section_title}
                        </span>
                        <div style={{ display: "flex", alignItems: "center", gap: "6px" }}>
                          {isHighlighted && activeCitationIdx && (
                            <span className="cited-flag">Cited Source [{activeCitationIdx}]</span>
                          )}
                          <span style={{ fontSize: "11px", color: "var(--text-muted)" }}>
                            Page {cl.page || 1}
                          </span>
                        </div>
                      </div>
                      <p className="preview-clause-text">{cl.text}</p>
                    </div>
                  );
                })}
              </>
            )}
          </div>
        </aside>
      </main>

      {showUploadModal && user.can_upload_contracts && (
        <div
          className="modal-backdrop"
          onClick={(e) => {
            if (e.target === e.currentTarget) setShowUploadModal(false);
          }}
        >
          <div className="modal-box">
            <div className="panel-header">
              <h3>
                <UploadCloud size={17} style={{ color: "var(--accent-indigo)" }} />
                <span>Upload &amp; Index New Contract (Admin Group)</span>
              </h3>
              <button type="button" className="utility-btn" onClick={() => setShowUploadModal(false)}>
                <X size={14} />
                <span>Close</span>
              </button>
            </div>

            <form onSubmit={handleUploadContract} className="modal-body">
              <div className="form-grid-2">
                <div>
                  <label className="field-label">Contract ID *</label>
                  <input
                    type="text"
                    className="plain-input"
                    placeholder="e.g., NDA-2026-201"
                    value={uploadForm.doc_id}
                    onChange={(e) => setUploadForm((p) => ({ ...p, doc_id: e.target.value }))}
                    required
                  />
                </div>
                <div>
                  <label className="field-label">Agreement Title *</label>
                  <input
                    type="text"
                    className="plain-input"
                    placeholder="e.g., Mutual NDA — Vertex Labs"
                    value={uploadForm.title}
                    onChange={(e) => setUploadForm((p) => ({ ...p, title: e.target.value }))}
                    required
                  />
                </div>
                <div>
                  <label className="field-label">Counterparty</label>
                  <input
                    type="text"
                    className="plain-input"
                    placeholder="e.g., Vertex Labs Inc."
                    value={uploadForm.counterparty}
                    onChange={(e) => setUploadForm((p) => ({ ...p, counterparty: e.target.value }))}
                  />
                </div>
                <div>
                  <label className="field-label">Contract Type</label>
                  <select
                    className="plain-input"
                    value={uploadForm.contract_type}
                    onChange={(e) => setUploadForm((p) => ({ ...p, contract_type: e.target.value }))}
                  >
                    <option value="MSA">MSA</option>
                    <option value="SOW">SOW</option>
                    <option value="NDA">NDA</option>
                    <option value="DPA">DPA</option>
                  </select>
                </div>
                <div>
                  <label className="field-label">Effective Year</label>
                  <input
                    type="number"
                    className="plain-input"
                    value={uploadForm.effective_year}
                    onChange={(e) => setUploadForm((p) => ({ ...p, effective_year: e.target.value }))}
                  />
                </div>
                <div>
                  <label className="field-label">Access Clearance Tier</label>
                  <select
                    className="plain-input"
                    value={uploadForm.access_level}
                    onChange={(e) => setUploadForm((p) => ({ ...p, access_level: e.target.value }))}
                  >
                    <option value="Standard">Standard (All Employees)</option>
                    <option value="Confidential">Confidential (Admin Group)</option>
                    <option value="Restricted">Restricted (Executive &amp; Legal Only)</option>
                  </select>
                </div>
              </div>

              <div>
                <label className="field-label">Contract File (.docx or .pdf) *</label>
                <input
                  type="file"
                  accept=".docx,.pdf"
                  className="plain-input"
                  onChange={(e) =>
                    setUploadForm((p) => ({ ...p, file: e.target.files?.[0] || null }))
                  }
                  required
                />
              </div>

              {uploadMsg && (
                <div
                  style={{
                    padding: "9px 12px",
                    borderRadius: "9px",
                    backgroundColor: "rgba(16, 185, 129, 0.14)",
                    color: "var(--accent-emerald)",
                    fontSize: "12.5px",
                    fontWeight: 600,
                    display: "flex",
                    alignItems: "center",
                    gap: "7px",
                  }}
                >
                  <CheckCircle2 size={15} />
                  <span>{uploadMsg}</span>
                </div>
              )}

              <div style={{ display: "flex", justifyContent: "flex-end", gap: "8px" }}>
                <button type="submit" className="primary-btn" disabled={uploading}>
                  {uploading ? <Loader2 size={15} className="spin" /> : <UploadCloud size={15} />}
                  <span>{uploading ? "Parsing & Indexing..." : "Upload & Index in ChromaDB"}</span>
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {showAdminMgmtModal && user.can_manage_admins && (
        <div
          className="modal-backdrop"
          onClick={(e) => {
            if (e.target === e.currentTarget) setShowAdminMgmtModal(false);
          }}
        >
          <div className="modal-box">
            <div className="panel-header">
              <h3>
                <Crown size={17} style={{ color: "var(--accent-amber)" }} />
                <span>Super Admin — Admin Group &amp; Role Management</span>
              </h3>
              <button type="button" className="utility-btn" onClick={() => setShowAdminMgmtModal(false)}>
                <X size={14} />
                <span>Close</span>
              </button>
            </div>

            <div className="modal-body">
              {adminMgmtErr && (
                <div className="login-error" style={{ marginBottom: 0 }}>
                  <ShieldAlert size={16} />
                  <span>{adminMgmtErr}</span>
                </div>
              )}

              {adminMgmtMsg && (
                <div
                  style={{
                    padding: "9px 12px",
                    borderRadius: "9px",
                    backgroundColor: "rgba(16, 185, 129, 0.14)",
                    color: "var(--accent-emerald)",
                    fontSize: "12.5px",
                    fontWeight: 600,
                    display: "flex",
                    alignItems: "center",
                    gap: "7px",
                  }}
                >
                  <CheckCircle2 size={15} />
                  <span>{adminMgmtMsg}</span>
                </div>
              )}

              <form onSubmit={handleCreateAdmin} style={{ display: "flex", flexDirection: "column", gap: "10px" }}>
                <strong style={{ fontSize: "13px" }}>Add New Admin Account</strong>
                <div className="form-grid-2">
                  <input
                    type="text"
                    className="plain-input"
                    placeholder="Full Name"
                    value={newAdminForm.full_name}
                    onChange={(e) => setNewAdminForm((p) => ({ ...p, full_name: e.target.value }))}
                    required
                  />
                  <input
                    type="text"
                    className="plain-input"
                    placeholder="Department (e.g., Legal)"
                    value={newAdminForm.department}
                    onChange={(e) => setNewAdminForm((p) => ({ ...p, department: e.target.value }))}
                  />
                  <input
                    type="email"
                    className="plain-input"
                    placeholder="Admin Email *"
                    value={newAdminForm.email}
                    onChange={(e) => setNewAdminForm((p) => ({ ...p, email: e.target.value }))}
                    required
                  />
                  <input
                    type="password"
                    className="plain-input"
                    placeholder="Temp Password (8+ chars, letters & numbers) *"
                    value={newAdminForm.password}
                    onChange={(e) => setNewAdminForm((p) => ({ ...p, password: e.target.value }))}
                    required
                  />
                </div>
                <div style={{ display: "flex", justifyContent: "flex-end" }}>
                  <button type="submit" className="primary-btn" disabled={adminActionBusy}>
                    <UserPlus size={14} />
                    <span>Create &amp; Add to Admin Group</span>
                  </button>
                </div>
              </form>

              <hr style={{ border: "none", borderTop: "1px solid var(--border-color)", margin: "4px 0" }} />

              <strong style={{ fontSize: "13px" }}>
                Workspace Users ({directoryUsers.length}) — Promote Common Users to Admin
              </strong>

              {directoryUsers.map((u) => (
                <div key={u.email} className="user-mgmt-row">
                  <div>
                    <div style={{ display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
                      <strong style={{ fontSize: "13px" }}>{u.full_name}</strong>
                      <span className={`role-chip ${u.role}`}>{u.role_label}</span>
                    </div>
                    <div style={{ fontSize: "11.5px", color: "var(--text-muted)", marginTop: "2px" }}>
                      {u.email} • {u.department}
                    </div>
                  </div>

                  <div>
                    {u.is_super_admin ? (
                      <span style={{ fontSize: "11.5px", color: "var(--text-muted)", fontWeight: 600 }}>
                        Protected
                      </span>
                    ) : u.is_admin ? (
                      <button
                        type="button"
                        className="utility-btn"
                        disabled={adminActionBusy}
                        onClick={() => handleDemoteAdmin(u.email)}
                      >
                        <UserMinus size={13} />
                        <span>Demote to Common</span>
                      </button>
                    ) : (
                      <button
                        type="button"
                        className="primary-btn"
                        style={{ padding: "6px 11px", fontSize: "12px" }}
                        disabled={adminActionBusy}
                        onClick={() => handlePromoteUser(u.email)}
                      >
                        <Shield size={13} />
                        <span>Promote to Admin</span>
                      </button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {showAuditModal && (
        <div
          className="modal-backdrop"
          onClick={(e) => {
            if (e.target === e.currentTarget) setShowAuditModal(false);
          }}
        >
          <div className="modal-box">
            <div className="panel-header">
              <h3>
                <History size={17} style={{ color: "var(--accent-indigo)" }} />
                <span>
                  {user.is_admin ? "Enterprise Smart Search Audit Logs" : "My Search Audit History"}
                </span>
              </h3>
              <button type="button" className="utility-btn" onClick={() => setShowAuditModal(false)}>
                <X size={14} />
                <span>Close</span>
              </button>
            </div>

            <div className="modal-body">
              {auditLogs.length === 0 ? (
                <div style={{ textAlign: "center", padding: "24px", color: "var(--text-muted)" }}>
                  No search audit entries recorded yet.
                </div>
              ) : (
                auditLogs.map((log, i) => (
                  <div key={log.id || i} className="audit-row">
                    <div
                      style={{
                        display: "flex",
                        justifyContent: "space-between",
                        gap: "8px",
                        flexWrap: "wrap",
                        marginBottom: "4px",
                      }}
                    >
                      <strong style={{ color: "var(--text-primary)" }}>{log.query_text}</strong>
                      <span style={{ color: "var(--text-muted)", fontSize: "11px" }}>
                        {log.created_at ? new Date(log.created_at).toLocaleString() : ""}
                      </span>
                    </div>
                    <div style={{ color: "var(--text-secondary)" }}>
                      User: <strong>{log.user_email}</strong> ({log.user_role}) • Clearance:{" "}
                      {(log.allowed_access_levels || []).join(", ")} • Cited:{" "}
                      {(log.cited_sources || [])
                        .map((c) => `${c.doc_id} §${c.section_number}`)
                        .join(", ") || "None"}
                    </div>
                  </div>
                ))
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
