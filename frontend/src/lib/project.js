// ============================================================
// Project result model
//
// Normalises the backend's `_build_project_result` payload
// (backend/api/routes.py) into view states. The rule enforced
// throughout this file: a status is only ever reported as a pass
// when the backend field says so, and anything unknown renders as
// "unknown"/"not run" rather than as a green check.
//
// Truthfulness rules enforced here:
//   * `build_success` decides build status. A successful dev-server
//     launch never implies a successful production build.
//   * `tests_available` decides whether a test verdict may be shown
//     at all. Absent tests render "No automated tests configured".
//   * `reviewer_status` is surfaced verbatim, including "stale",
//     "fix_required" and "human_review_required".
//   * build and run commands are reported as separate fields.
// ============================================================

export const VERDICT = {
    PASS: "pass",
    FAIL: "fail",
    PENDING: "pending",
    UNKNOWN: "unknown",
    SKIPPED: "skipped",
};

/** npm scripts that start a long-running dev server, never a build. */
const DEV_SCRIPTS = new Set(["dev", "start", "serve", "preview", "watch"]);

/**
 * @param {object|null} project raw `project` object from the SSE
 *   completion event
 * @returns {object|null} view model, or null when there is no project
 */
export function normaliseProject(project) {
    if (!project || typeof project !== "object") {
        return null;
    }

    const technologies = toStringList(project.technologies);
    const filesCreated = toStringList(project.files_created);
    const errors = toStringList(project.errors);
    const errorHistory = toStringList(project.error_history);
    const suggestions = toStringList(project.suggestions);

    const location = firstString(
        project.project_location,
        project.workspace
    );

    const url = validHttpUrl(project.url);
    const port = toPort(project.port);

    return {
        name: firstString(project.project_name) || "Untitled Project",
        description: firstString(project.description),
        location,
        workspaceName: location ? location.split(/[\\/]/).filter(Boolean).pop() : "",

        technologies,
        filesCreated,
        errors,
        // Everything ever recorded, including failures a later
        // attempt repaired. `errors` alone would hide them.
        errorHistory,
        suggestions,

        url,
        port,

        // Overall verdict, straight from the backend.
        success: project.success === true,

        build: readBuild(project),
        run: readRun(project),
        execution: readExecution(project),
        validation: readValidation(project),
        tests: readTests(project),
        review: readReview(project),

        fixAttempts: toNonNegativeInt(project.fix_attempts),

        runCommands: toStringList(project.run_commands),
    };
}

/**
 * Build status. Uses `build_success` / `build_command` /
 * `build_exit_code` only.
 */
function readBuild(project) {
    const command = firstString(project.build_command);
    const exitCode = project.build_exit_code;

    const raw = project.build_success;

    let verdict;

    if (raw === true) {
        verdict = VERDICT.PASS;
    } else if (raw === false) {
        verdict = VERDICT.FAIL;
    } else {
        // Field absent: the backend did not report a build result.
        verdict = VERDICT.UNKNOWN;
    }

    return {
        verdict,
        command,
        exitCode: exitCode === null || exitCode === undefined ? null : Number(exitCode),
        hasResult: raw !== undefined && raw !== null,
        // A command the backend declared but never executed must not
        // be presented as a completed build.
        executed: raw !== undefined && raw !== null,
    };
}

/**
 * Development launch. `run_command` is reported separately from the
 * production build command so the two are never conflated.
 */
function readRun(project) {
    const command = firstString(project.run_command);
    const extras = toStringList(project.run_commands).filter(
        (cmd) => cmd !== command
    );

    return {
        verdict: project.execution_success === true ? VERDICT.PASS
            : project.execution_success === false ? VERDICT.FAIL
                : VERDICT.UNKNOWN,
        command,
        // Install + extra launch steps the backend suggested.
        extras,
        isDevServer: isDevCommand(command),
    };
}

/**
 * Runtime status of the launched application.
 */
function readExecution(project) {
    const raw = project.execution_success;

    return {
        verdict: raw === true ? VERDICT.PASS
            : raw === false ? VERDICT.FAIL
                : VERDICT.UNKNOWN,
    };
}

function readValidation(project) {
    const raw = project.validation_passed;

    return {
        verdict: raw === true ? VERDICT.PASS
            : raw === false ? VERDICT.FAIL
                : VERDICT.UNKNOWN,
    };
}

/**
 * Test verdict. `tests_available` gates everything: a project with no
 * suite must never render as "tests passed" or "tests failed".
 */
function readTests(project) {
    const available = project.tests_available === true;
    const passed = project.tests_passed === true;

    const count = toNonNegativeInt(project.tests_run);
    const reason = firstString(project.tests_reason);

    // `tests_status` names the outcome the booleans cannot express:
    // a project with no suite is not a project with failing tests.
    const status = firstString(project.tests_status).toLowerCase();

    let verdict;

    if (status === "not_available") {
        verdict = VERDICT.SKIPPED;
    } else if (status === "not_run") {
        verdict = VERDICT.PENDING;
    } else if (status === "passed") {
        verdict = VERDICT.PASS;
    } else if (status === "failed") {
        verdict = VERDICT.FAIL;
    } else if (!available) {
        verdict = VERDICT.SKIPPED;
    } else {
        verdict = passed ? VERDICT.PASS : VERDICT.FAIL;
    }

    return {
        verdict,
        available,
        passed,
        status,
        count: available ? count : 0,
        // Only shown when the backend supplied its own explanation.
        reason: reason || null,
    };
}

/**
 * Final reviewer status, mapped from the backend's
 * `_reviewer_status()` vocabulary without softening it.
 */
function readReview(project) {
    const raw = firstString(project.reviewer_status).toLowerCase();

    const map = {
        completed: {
            verdict: VERDICT.PASS,
            label: "Review clean",
            detail: "The reviewer approved the delivered project.",
        },
        not_run: {
            verdict: VERDICT.UNKNOWN,
            label: "Not reviewed",
            detail: "No final review was recorded for this run.",
        },
        fix_required: {
            verdict: VERDICT.FAIL,
            label: "Fix required",
            detail: "The reviewer reported outstanding issues.",
        },
        human_review_required: {
            verdict: VERDICT.PENDING,
            label: "Human review required",
            detail: "The reviewer escalated this project to you.",
        },
        stale: {
            verdict: VERDICT.PENDING,
            label: "Review out of date",
            detail: "Agents ran after the last review, so it no longer describes this state.",
        },
    };

    if (map[raw]) {
        return { ...map[raw], raw: raw };
    }

    return {
        verdict: VERDICT.UNKNOWN,
        label: raw ? raw.replace(/_/g, " ") : "Unknown",
        detail: "The backend reported a reviewer status this build does not recognise.",
        raw,
    };
}

/**
 * Copy actions offered by the result card. Only actions that can be
 * performed with data the backend actually returned.
 */
export function buildProjectActions(project) {
    if (!project) {
        return [];
    }

    const actions = [];

    if (project.location) {
        actions.push({
            id: "copy-location",
            label: "Copy workspace path",
            value: project.location,
        });
    }

    if (project.build.command) {
        actions.push({
            id: "copy-build",
            label: "Copy build command",
            value: project.build.command,
        });
    }

    if (project.run.command) {
        actions.push({
            id: "copy-run",
            label: "Copy run command",
            value: project.run.command,
        });
    }

    if (project.url) {
        actions.push({
            id: "open-url",
            label: `Open ${project.url}`,
            href: project.url,
        });
    }

    return actions;
}

/**
 * True when the reported run command is a dev server rather than a
 * production build. Used to label commands clearly in the UI.
 */
export function isDevCommand(command) {
    const script = scriptName(command);

    return script ? DEV_SCRIPTS.has(script) : false;
}

function scriptName(command) {
    const tokens = String(command || "").trim().split(/\s+/).filter(Boolean);

    if (
        tokens.length >= 3 &&
        /^(npm|npx)(\.cmd|\.exe)?$/i.test(tokens[0]) &&
        /^run$/i.test(tokens[1])
    ) {
        return tokens[2].toLowerCase();
    }

    return "";
}

/**
 * Short headline for the result card. Derived from the backend's own
 * `success` flag, never re-decided by the frontend.
 */
export function projectHeadline(project) {
    if (!project) {
        return null;
    }

    if (project.success) {
        return {
            tone: "success",
            title: "Project generated",
            detail: "The LoqAI pipeline reported a successful run.",
        };
    }

    return {
        tone: "failure",
        title: "Project generated with failures",
        detail: "The LoqAI pipeline reported an unsuccessful run. Details below.",
    };
}

/**
 * Status rows for the result card's verification grid, in a fixed
 * order so the card does not reflow between runs.
 */
export function projectStatusRows(project) {
    if (!project) {
        return [];
    }

    return [
        {
            id: "build",
            label: "Production build",
            ...project.build,
            note: project.build.executed
                ? null
                : "The backend reported no build result.",
        },
        {
            id: "validation",
            label: "Validation",
            ...project.validation,
        },
        {
            id: "execution",
            label: "Execution",
            ...project.execution,
        },
        {
            id: "tests",
            label: "Tests",
            ...project.tests,
            note: project.tests.available ? null : project.tests.reason,
        },
        {
            id: "review",
            label: "Final review",
            ...project.review,
        },
    ];
}

function toStringList(value) {
    if (!Array.isArray(value)) {
        return [];
    }

    return value
        .filter((item) => item !== null && item !== undefined && item !== "")
        .map((item) => String(item));
}

function toNonNegativeInt(value) {
    const numeric = Number(value);

    if (!Number.isFinite(numeric) || numeric < 0) {
        return 0;
    }

    return Math.round(numeric);
}

function toPort(value) {
    const numeric = Number(value);

    if (!Number.isFinite(numeric) || numeric <= 0 || numeric > 65535) {
        return null;
    }

    return Math.round(numeric);
}

function firstString(...values) {
    for (const value of values) {
        if (typeof value === "string" && value.trim()) {
            return value.trim();
        }
    }

    return "";
}

/**
 * Only http(s) URLs may be opened. Anything else (javascript:, a bare
 * path, an empty string) is rejected rather than rendered as a link.
 */
function validHttpUrl(value) {
    const text = firstString(value);

    if (!text) {
        return null;
    }

    try {
        const url = new URL(text);

        return url.protocol === "http:" || url.protocol === "https:"
            ? url.toString()
            : null;
    } catch {
        return null;
    }
}
