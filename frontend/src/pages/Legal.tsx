import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { Logo } from "../components/Logo";

// Bracketed values are placeholders the business owner must supply before launch.
const P = ({ children }: { children: ReactNode }) => (
  <mark className="rounded bg-amber-100 px-1 text-amber-900">[{children}]</mark>
);

function LegalShell({ title, updated, children }: { title: string; updated: ReactNode; children: ReactNode }) {
  return (
    <div className="min-h-screen bg-white">
      <header className="border-b border-line">
        <div className="mx-auto flex h-14 max-w-3xl items-center justify-between px-4">
          <Link to="/"><Logo /></Link>
          <nav className="flex gap-4 text-sm text-ink-muted">
            <Link to="/privacy" className="hover:text-ink">Privacy</Link>
            <Link to="/terms" className="hover:text-ink">Terms</Link>
          </nav>
        </div>
      </header>
      <article className="mx-auto max-w-3xl px-4 py-10 text-sm leading-relaxed text-ink [&_h2]:mt-8 [&_h2]:text-base [&_h2]:font-bold [&_li]:mt-1 [&_p]:mt-3 [&_ul]:mt-2 [&_ul]:list-disc [&_ul]:pl-5">
        <h1 className="text-2xl font-bold">{title}</h1>
        <p className="text-ink-muted">Last updated: {updated}</p>
        <p className="rounded-md border border-amber-200 bg-amber-50 p-3 text-amber-900">
          Highlighted text in brackets is a placeholder. The operator of this Finora deployment must replace it with
          accurate details and have this document reviewed by a qualified legal professional before public launch.
        </p>
        {children}
      </article>
    </div>
  );
}

export function Privacy() {
  return (
    <LegalShell title="Privacy Policy" updated={<P>date of publication</P>}>
      <p>This policy explains how <P>legal entity name</P> ("we") processes information when you use Finora.</p>

      <h2>1. Information we collect</h2>
      <ul>
        <li>Account information: your name, email address and a one-way hash of your password. We never store your password in readable form.</li>
        <li>Business information: business name, industry, GSTIN and settings you enter.</li>
        <li>Documents you upload, such as invoices, and the data extracted from them (vendor names, invoice numbers, dates, amounts, tax and line items).</li>
        <li>Records you create: transactions, payments you report, categorizations, corrections and approval decisions.</li>
        <li>Activity and audit records: sign-ins, workflow runs, agent actions and decisions, with timestamps.</li>
        <li>Technical data needed to operate the service, such as IP addresses used for rate limiting and security.</li>
      </ul>

      <h2>2. How business documents are processed</h2>
      <p>Uploaded PDFs are stored in storage partitioned by business. Text is extracted with PyMuPDF and, for scanned pages, optical character recognition. Extracted text and fields are stored in the database so the AI agents can process them. Text inside documents is treated strictly as data and cannot instruct the agents.</p>

      <h2>3. AI service providers and third-party processing</h2>
      <p>When this deployment is configured in live mode, excerpts of document text, invoice fields and computed financial figures are sent to the configured language model provider: <P>OpenAI, L.L.C. and/or Google LLC (Gemini API), as configured</P>. These providers process the data to return structured results under their own terms and data-use policies, which you should review. In demo mode no data is sent to any AI provider. The current mode is shown in the application header.</p>
      <p>Other processors: <P>hosting provider, database provider, email provider, if any</P>.</p>

      <h2>4. Why we process information</h2>
      <ul>
        <li>To provide the service you request: extraction, categorization, duplicate checks, summaries and reports.</li>
        <li>To secure the service, prevent abuse and maintain audit records.</li>
        <li>To comply with legal obligations that apply to us.</li>
      </ul>
      <p>We do not sell your data and do not use your business documents to train our own models.</p>

      <h2>5. Data retention</h2>
      <p>Account and business data are kept while your account is active. Deleted documents are removed from storage together with their extracted records. Audit logs are kept for <P>retention period</P>. After account closure, data is deleted within <P>deletion period</P> unless the law requires longer retention.</p>

      <h2>6. Security practices</h2>
      <ul>
        <li>Passwords hashed with bcrypt; sessions use signed, expiring tokens.</li>
        <li>Every request is authorized against your business membership on the server, so one business cannot access another's records.</li>
        <li>Uploads are validated for type and size; files are stored under server-generated names.</li>
        <li>API keys for AI providers are kept on the server and never sent to the browser.</li>
        <li>Agents can use only a fixed set of permitted tools, and every tool call is logged.</li>
      </ul>
      <p>No system is perfectly secure. Report security concerns to <P>security contact email</P>.</p>

      <h2>7. Your rights</h2>
      <p>Subject to applicable law, including <P>applicable data protection law, for example India's Digital Personal Data Protection Act, 2023</P>, you may request access to, correction of, or deletion of your personal data, and withdraw consent where processing relies on consent. Contact us using the details below.</p>

      <h2>8. Contact information</h2>
      <p>Data controller: <P>legal entity name</P>, <P>registered address</P>. Email: <P>privacy contact email</P>. Grievance officer, where required: <P>name and contact</P>.</p>
    </LegalShell>
  );
}

export function Terms() {
  return (
    <LegalShell title="Terms and Conditions" updated={<P>date of publication</P>}>
      <p>These terms govern your use of Finora, provided by <P>legal entity name</P>. By creating an account you agree to them.</p>

      <h2>1. Permitted use</h2>
      <ul>
        <li>Use Finora to organize and review the financial documents and records of a business you are authorized to act for.</li>
        <li>Do not upload content you have no right to process, malware, or documents designed to manipulate automated systems.</li>
        <li>Do not attempt to access other businesses' data, bypass rate limits or security controls, or reverse engineer the service.</li>
      </ul>

      <h2>2. Your responsibilities</h2>
      <ul>
        <li>Keep your login credentials confidential and tell us promptly about unauthorized use.</li>
        <li>Ensure the information you upload and enter is accurate and lawfully obtained.</li>
        <li>Review and verify every result before relying on it, including extracted fields, categories, duplicate decisions and reports.</li>
      </ul>

      <h2>3. AI limitations</h2>
      <p>Finora uses automated rules and, in live mode, third-party language models. These can misread documents, miss information or produce incorrect classifications and descriptions. Financial totals are calculated deterministically from stored records, but they are only as accurate as those records. AI-generated observations are labelled as such and are not verified facts.</p>

      <h2>4. Financial, accounting and tax disclaimer</h2>
      <p>Finora is a decision-support tool. It does not provide accounting, tax, audit, legal or investment advice, and it does not file returns. Compliance reminders are based on deadlines you configure and may be incomplete or out of date. Consult a qualified professional before making financial, tax or legal decisions.</p>

      <h2>5. Human verification</h2>
      <p>Actions marked for approval, such as confirming a duplicate invoice or approving a customer reminder, require your decision and are recorded with your identity. Finora never initiates payments or moves money; payments shown are records you enter. Reminder drafts are not sent by Finora.</p>

      <h2>6. Limitation of liability</h2>
      <p>To the extent permitted by law, the service is provided "as is", and <P>legal entity name</P> is not liable for indirect or consequential losses, or for losses arising from reliance on unverified outputs. Our total liability is limited to <P>liability cap, for example fees paid in the previous 12 months</P>. Nothing in these terms limits liability that cannot be limited by law.</p>

      <h2>7. Suspension and termination</h2>
      <p>You may close your account at any time. We may suspend or terminate access for breach of these terms, security risks or legal requirements, with notice where reasonably possible. On termination, data is handled as described in the Privacy Policy.</p>

      <h2>8. Changes and governing law</h2>
      <p>We will notify users of material changes to these terms. These terms are governed by the laws of <P>jurisdiction</P>, with courts at <P>city</P> having jurisdiction. Contact: <P>support contact email</P>.</p>
    </LegalShell>
  );
}
