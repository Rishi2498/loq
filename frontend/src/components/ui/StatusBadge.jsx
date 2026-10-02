import { CheckCircle2, CircleDashed, CircleSlash, Loader2, XCircle } from "lucide-react";

import { VERDICT } from "../../lib/project";
import { STAGE_STATUS } from "../../lib/pipeline";

/**
 * Compact status pill shared by the timeline, the result card and the
 * top bar. One visual vocabulary for every status in the app.
 */

const VERDICT_TONE = {
    [VERDICT.PASS]: "success",
    [VERDICT.FAIL]: "danger",
    [VERDICT.PENDING]: "warning",
    [VERDICT.UNKNOWN]: "neutral",
    [VERDICT.SKIPPED]: "muted",
};

const VERDICT_ICON = {
    [VERDICT.PASS]: CheckCircle2,
    [VERDICT.FAIL]: XCircle,
    [VERDICT.PENDING]: Loader2,
    [VERDICT.UNKNOWN]: CircleDashed,
    [VERDICT.SKIPPED]: CircleSlash,
};

const VERDICT_LABEL = {
    [VERDICT.PASS]: "Passed",
    [VERDICT.FAIL]: "Failed",
    [VERDICT.PENDING]: "Pending",
    [VERDICT.UNKNOWN]: "Not reported",
    [VERDICT.SKIPPED]: "Not applicable",
};

const STAGE_TONE = {
    [STAGE_STATUS.COMPLETED]: "success",
    [STAGE_STATUS.RUNNING]: "active",
    [STAGE_STATUS.FAILED]: "danger",
    [STAGE_STATUS.SKIPPED]: "muted",
    [STAGE_STATUS.WAITING]: "neutral",
};

const STAGE_ICON = {
    [STAGE_STATUS.COMPLETED]: CheckCircle2,
    [STAGE_STATUS.RUNNING]: Loader2,
    [STAGE_STATUS.FAILED]: XCircle,
    [STAGE_STATUS.SKIPPED]: CircleSlash,
    [STAGE_STATUS.WAITING]: CircleDashed,
};

const STAGE_LABEL = {
    [STAGE_STATUS.COMPLETED]: "Completed",
    [STAGE_STATUS.RUNNING]: "Running",
    [STAGE_STATUS.FAILED]: "Failed",
    [STAGE_STATUS.SKIPPED]: "Skipped",
    [STAGE_STATUS.WAITING]: "Waiting",
};

export default function StatusBadge({
    verdict,
    stageStatus,
    label,
    tone: toneOverride,
    icon: IconOverride,
    pulse = false,
    size = "md",
    title,
    children,
}) {
    const stage = Boolean(stageStatus);

    const tone =
        toneOverride ||
        (stage ? STAGE_TONE[stageStatus] : VERDICT_TONE[verdict]) ||
        "neutral";

    const Icon =
        IconOverride ||
        (stage ? STAGE_ICON[stageStatus] : VERDICT_ICON[verdict]) ||
        CircleDashed;

    const text =
        label ||
        children ||
        (stage ? STAGE_LABEL[stageStatus] : VERDICT_LABEL[verdict]) ||
        "";

    const spinning =
        pulse ||
        tone === "active" ||
        (stage ? stageStatus === STAGE_STATUS.RUNNING : verdict === VERDICT.PENDING);

    return (
        <span
            className={`badge badge-${tone} badge-${size}`}
            title={title || text || undefined}
        >
            <Icon
                size={size === "sm" ? 11 : 12}
                className={spinning ? "badge-spin" : undefined}
                aria-hidden="true"
            />

            {text ? <span className="badge-label">{text}</span> : null}
        </span>
    );
}

export function stageTone(status) {
    return STAGE_TONE[status] || "neutral";
}

export function stageLabel(status) {
    return STAGE_LABEL[status] || "Unknown";
}
