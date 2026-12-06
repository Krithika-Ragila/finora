import { CheckSquare } from "lucide-react";
import { useState } from "react";
import { ApprovalCard } from "../components/ApprovalCard";
import { Button, Card, EmptyState, ErrorBox, PageHeader, Spinner } from "../components/ui";
import { useApi } from "../lib/hooks";
import type { Approval } from "../lib/types";

const TABS = [["pending", "Pending"], ["approved", "Approved"], ["rejected", "Rejected"]] as const;

export default function Approvals() {
  const [tab, setTab] = useState<(typeof TABS)[number][0]>("pending");
  const { data, error, loading, reload } = useApi<Approval[]>(`/approvals?status=${tab}`);
  return (
    <div>
      <PageHeader title="Human Approval Center"
        description="Agents escalate uncertain or sensitive actions here. Nothing in this list affects your totals until you decide, and every decision is stored with your name." />
      <div className="mb-4 flex gap-1" role="tablist">
        {TABS.map(([k, l]) => (
          <Button key={k} role="tab" aria-selected={tab === k} size="sm" variant={tab === k ? "dark" : "secondary"} onClick={() => setTab(k)}>{l}</Button>
        ))}
      </div>
      {loading ? <Spinner /> : error ? <ErrorBox message={error} onRetry={reload} /> : !data?.length ? (
        <Card><EmptyState icon={<CheckSquare className="h-5 w-5" />} title={tab === "pending" ? "Nothing waiting for you" : `No ${tab} requests`}
          body={tab === "pending" ? "When an agent needs a decision, for example about a suspected duplicate, it appears here." : "Decided requests will be listed here."} /></Card>
      ) : (
        <div className="space-y-3">{data.map((a) => <ApprovalCard key={a.id} approval={a} onDecided={reload} />)}</div>
      )}
    </div>
  );
}
