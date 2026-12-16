
let liveStream = null;
let liveSocket = null;
let liveTimer = null;

const API_BASE = "https://trinetra-lite-backend.onrender.com";

const $ = (id) => document.getElementById(id);

let latestAnalysis = null;
let sessions = [];
let alerts = [];

// DATE AND TIME

function updateClock() {
    $("currentDate").textContent = new Date().toLocaleString();
}

updateClock();
setInterval(updateClock, 1000);


// BACKEND HEALTH

async function checkBackend() {
    try {
        const response = await fetch(`${API_BASE}/api/health`);

        if (!response.ok) {
            throw new Error("Backend unavailable");
        }

        const data = await response.json();

        $("backendStatus").textContent = "Backend Connected";
        $("databaseStatus").textContent =
            `Database: ${data.database || "Connected"}`;

    } catch (error) {
        $("backendStatus").textContent = "Backend Disconnected";
        $("databaseStatus").textContent = "Please start the FastAPI server";
    }
}


// NORMALIZE API RESPONSES

function getList(data, possibleKeys) {
    if (Array.isArray(data)) return data;

    for (const key of possibleKeys) {
        if (Array.isArray(data?.[key])) {
            return data[key];
        }
    }

    return [];
}


// LOAD SESSIONS

async function loadSessions() {
    try {
        const response = await fetch(`${API_BASE}/api/sessions`);

        if (!response.ok) {
            throw new Error("Could not load sessions");
        }

        const data = await response.json();

        sessions = getList(data, ["sessions", "items", "results"]);

        $("totalAnalyses").textContent = sessions.length;

        const completed = sessions.filter(
            session => String(session.status || "").toLowerCase() === "completed"
        );

        $("completedAnalyses").textContent = completed.length;

        renderSessionHistory();

    } catch (error) {
        console.error("Session loading error:", error);
    }
}


// LOAD ALERTS

async function loadAlerts() {
    try {
        const response = await fetch(`${API_BASE}/api/alerts`);

        if (!response.ok) {
            throw new Error("Could not load alerts");
        }

        const data = await response.json();

        alerts = getList(data, ["alerts", "items", "results"]);

        $("totalAlerts").textContent = alerts.length;

        renderAlerts();

    } catch (error) {
        console.error("Alert loading error:", error);
    }
}


// RENDER ALERTS


function renderAlerts() {

    const container = $("alertList");
    const allContainer = $("allAlerts");

    const high = alerts.filter(
        a => String(a.severity).toUpperCase() === "HIGH"
    );

    const medium = alerts.filter(
        a => String(a.severity).toUpperCase() === "MEDIUM"
    );

    const low = alerts.filter(
        a => String(a.severity).toUpperCase() === "LOW"
    );

    $("alertTotal").textContent = alerts.length;
    $("highAlerts").textContent = high.length;
    $("mediumAlerts").textContent = medium.length;
    $("lowAlerts").textContent = low.length;

    if (alerts.length === 0) {
        container.innerHTML =
            `<p class="empty-state">No alerts recorded yet.</p>`;

        allContainer.innerHTML =
            `<p class="empty-state">No alerts available.</p>`;

        return;
    }

    const recent = [...alerts].reverse().slice(0, 6);

    container.innerHTML = recent.map(alert => {

        const severity = String(
            alert.severity || "LOW"
        ).toLowerCase();

        return `
            <div class="alert-item ${severity}">
                <strong>${escapeHTML(alert.event || "Detection Alert")}</strong>

                <p>
                    ${escapeHTML(alert.object_name || "Object")}
                    -
                    <span class="severity-${severity}">
                        ${escapeHTML(alert.severity || "LOW")}
                    </span>
                </p>

                <p>
                    Count: ${escapeHTML(alert.detected_count ?? "-")}
                    | Threshold: ${escapeHTML(alert.threshold ?? "-")}
                </p>
            </div>
        `;

    }).join("");

    allContainer.innerHTML = `
        <table>
            <thead>
                <tr>
                    <th>Alert ID</th>
                    <th>Event</th>
                    <th>Object</th>
                    <th>Detected Count</th>
                    <th>Threshold</th>
                    <th>Severity</th>
                    <th>Timestamp</th>
                </tr>
            </thead>

            <tbody>
                ${alerts.map(alert => `
                    <tr>
                        <td>#${escapeHTML(alert.id ?? "-")}</td>
                        <td>${escapeHTML(alert.event || "-")}</td>
                        <td>${escapeHTML(alert.object_name || "-")}</td>
                        <td>${escapeHTML(alert.detected_count ?? "-")}</td>
                        <td>${escapeHTML(alert.threshold ?? "-")}</td>
                        <td>
                            <span class="severity-${String(alert.severity || "LOW").toLowerCase()}">
                                ${escapeHTML(alert.severity || "-")}
                            </span>
                        </td>
                        <td>${formatDate(alert.timestamp)}</td>
                    </tr>
                `).join("")}
            </tbody>
        </table>
    `;
}



// RENDER SESSION HISTORY


function renderSessionHistory() {
    const container = $("detectionHistory");

    const completed = sessions.filter(
        session =>
            String(session.status || "").toLowerCase() === "completed"
    );

    $("historyTotal").textContent = sessions.length;
    $("historyCompleted").textContent = completed.length;

    if (!sessions.length) {
        container.innerHTML =
            `<p class="empty-state">No analysis history available.</p>`;
        return;
    }

    container.innerHTML = `
        <table>
            <thead>
                <tr>
                    <th>Session ID</th>
                    <th>Video Filename</th>
                    <th>Input Type</th>
                    <th>Status</th>
                    <th>Started At</th>
                </tr>
            </thead>

            <tbody>
                ${sessions.map(session => `
                    <tr>
                        <td>#${escapeHTML(session.id ?? "-")}</td>
                        <td>${escapeHTML(session.filename || "-")}</td>
                        <td>${escapeHTML(session.input_type || "-")}</td>
                        <td>${escapeHTML(session.status || "-")}</td>
                        <td>${formatDate(session.started_at)}</td>
                    </tr>
                `).join("")}
            </tbody>
        </table>
    `;
}

async function refreshDashboard() {
    await Promise.all([
        checkBackend(),
        loadSessions(),
        loadAlerts()
    ]);

    renderReports();
}

$("refreshBtn").addEventListener("click", refreshDashboard);



// SHOW DETECTION SUMMARY

function renderDetectionSummary(counts) {
    const container = $("detectionSummary");
    const entries = Object.entries(counts || {});

    if (!entries.length) {
        container.innerHTML =
            `<p class="empty-state">No detection statistics available.</p>`;
        return;
    }

    const maximum = Math.max(
        1,
        ...entries.map(([, count]) => Number(count) || 0)
    );

    container.innerHTML = entries.map(([name, count]) => {
        const value = Number(count) || 0;
        const width = (value / maximum) * 100;

        return `
            <div class="detection-row">
                <span>${escapeHTML(name)}</span>
                <div class="bar-track">
                    <div class="bar-fill"
                         style="width:${width}%"></div>
                </div>
                <strong>${value}</strong>
            </div>
        `;
    }).join("");

}


// VIDEO FILE SELECTION

$("videoFile").addEventListener("change", function () {
    const file = this.files[0];

    if (!file) return;

    $("uploadMessage").textContent = `Selected: ${file.name}`;

    const localURL = URL.createObjectURL(file);

    $("processedVideo").hidden = false;
    $("processedVideo").src = localURL;
    $("videoPlaceholder").hidden = true;
});


// UPLOAD AND ANALYSE VIDEO

$("analyseBtn").addEventListener("click", async function () {
    const file = $("videoFile").files[0];

    if (!file) {
        $("uploadMessage").textContent = "Please choose a video first.";
        return;
    }

    const allowedExtensions = ["mp4", "avi", "mov", "mkv"];
    const extension = file.name.split(".").pop().toLowerCase();

    if (!allowedExtensions.includes(extension)) {
        $("uploadMessage").textContent = "Unsupported video format.";
        return;
    }

    const formData = new FormData();
    formData.append("file", file);

    this.disabled = true;
    this.textContent = "Analysing...";
    $("uploadMessage").textContent =
        "Uploading video and running YOLOv8 analysis. Please wait...";

    try {
        const response = await fetch(`${API_BASE}/api/upload-video`, {
            method: "POST",
            body: formData
        });

        const result = await response.json();

        if (!response.ok) {
            throw new Error(result.detail || "Video analysis failed");
        }

        latestAnalysis = result;

        $("uploadMessage").textContent =
            `Analysis completed successfully. Session ID: ${result.session_id}`;

        $("processedVideo").src =
            `${API_BASE}${result.processed_video_url}`;

        $("processedVideo").hidden = false;
        $("videoPlaceholder").hidden = true;

        $("trackedObjects").textContent =
            result.unique_tracked_objects ?? 0;

        renderDetectionSummary(result.maximum_counts);

        await refreshDashboard();

    } catch (error) {
        $("uploadMessage").textContent = `Error: ${error.message}`;
        console.error(error);

    } finally {
        this.disabled = false;
        this.textContent = "Start Analysis";
    }
});


// NAVIGATION

document.querySelectorAll(".nav-link").forEach(link => {
    link.addEventListener("click", event => {
        event.preventDefault();

        const page = link.dataset.page;

        document.querySelectorAll(".page-section").forEach(section => {
            section.hidden = section.id !== page;
        });

        document.querySelectorAll(".nav-link").forEach(item => {
            item.classList.remove("active");
        });

        link.classList.add("active");

        const titles = {
            dashboard: "Dashboard",
            cameras: "Cameras",
            detections: "Detections",
            alerts: "Alerts",
            live: "Live Stream",
            settings: "Settings"
        };

        $("pageTitle").textContent = titles[page] || "Dashboard";
    });
});


// REFRESH DASHBOARD

async function refreshDashboard() {
    console.log("Refresh button clicked!");

    try {
        await Promise.all([
            checkBackend(),
            loadSessions(),
            loadAlerts()
        ]);

        if (typeof renderReports === "function") {
            renderReports();
        }

        console.log("Dashboard refreshed successfully!");

    } catch (error) {
        console.error("Dashboard refresh failed:", error);
    }
}

const refreshButton = document.getElementById("refreshBtn");

if (refreshButton) {
    refreshButton.addEventListener("click", refreshDashboard);
}


// MOBILE SIDEBAR

$("menuBtn").addEventListener("click", () => {
    $("menuBtn").classList.toggle("selected");
    document.querySelector(".sidebar").classList.toggle("mobile-open");
});


// SAFE DISPLAY HELPERS

function escapeHTML(value) {
    return String(value ?? "").replace(/[&<>"']/g, character => ({
        "&": "&amp;",
        "<": "&lt;",
        ">": "&gt;",
        '"': "&quot;",
        "'": "&#39;"
    })[character]);
}

function formatDate(value) {
    if (!value) return "-";

    const date = new Date(value);

    return Number.isNaN(date.getTime())
        ? escapeHTML(value)
        : escapeHTML(date.toLocaleString());
}



const liveVideo = $("liveVideo");
const cameraVideo = document.createElement("video");

cameraVideo.autoplay = true;
cameraVideo.playsInline = true;
cameraVideo.muted = true;


async function startLiveCamera() {
    try {
        $("liveStatus").textContent = "Requesting camera access...";

        // Open browser camera
        liveStream = await navigator.mediaDevices.getUserMedia({
            video: true,
            audio: false
        });

        cameraVideo.srcObject = liveStream;
        await cameraVideo.play();

        console.log("Camera started successfully.");

        $("liveStatus").textContent = "Camera opened. Connecting to AI...";

        // Connect to backend
        const WS_BASE = API_BASE.replace(/^http/, "ws");

liveSocket = new WebSocket(
    `${WS_BASE}/ws/live-detection`
);

        liveSocket.onopen = () => {
            $("liveStatus").textContent =
                "Camera connected. AI detection running.";

            $("liveIndicator").textContent = "● ONLINE";

            liveTimer = setInterval(sendLiveFrame, 500);
        };

        liveSocket.onmessage = (event) => {
            const result = JSON.parse(event.data);

            console.log("LIVE DETECTION RESPONSE:", result);

            if (result.error) {
                $("liveStatus").textContent = result.error;
                return;
            }

            if (result.counts) {
                renderLiveCounts(result.counts);
            }

            if (result.alerts) {
                renderLiveAlerts(result.alerts);
            }

            if (result.annotated_frame) {
                liveVideo.src =
                    "data:image/jpeg;base64," +
                    result.annotated_frame;
            } else {
                console.error("Annotated frame missing!");
            }
        };

        liveSocket.onerror = (error) => {
            console.error("WebSocket error:", error);
            $("liveStatus").textContent =
                "WebSocket connection error.";
        };

        liveSocket.onclose = () => {
            $("liveStatus").textContent =
                "Live connection closed.";

            $("liveIndicator").textContent = "● OFFLINE";
        };

    } catch (error) {
        console.error("Camera error:", error);

        $("liveStatus").textContent =
            "Camera access failed: " + error.message;
    }
}


function sendLiveFrame() {
    if (
        !cameraVideo ||
        !liveSocket ||
        liveSocket.readyState !== WebSocket.OPEN ||
        cameraVideo.videoWidth === 0
    ) {
        return;
    }

    const canvas = document.createElement("canvas");

    canvas.width = cameraVideo.videoWidth;
    canvas.height = cameraVideo.videoHeight;

    const context = canvas.getContext("2d");

    context.drawImage(
        cameraVideo,
        0,
        0,
        canvas.width,
        canvas.height
    );

    canvas.toBlob((blob) => {
        if (
            blob &&
            liveSocket &&
            liveSocket.readyState === WebSocket.OPEN
        ) {
            liveSocket.send(blob);
        }
    }, "image/jpeg", 0.7);
}

function renderLiveCounts(counts) {
    $("liveCounts").innerHTML = Object.entries(counts)
        .map(([name, count]) => `
            <div class="detection-row">
                <div class="detection-label">
                    <span>${escapeHTML(name)}</span>
                    <strong>${escapeHTML(count)}</strong>
                </div>
            </div>
        `).join("");
}

function renderLiveAlerts(alerts) {
    if (!alerts.length) {
        $("liveAlerts").innerHTML = "No live alerts.";
        return;
    }

    $("liveAlerts").innerHTML = alerts.map(alert => `
        <div class="alert-item">
            <strong>${escapeHTML(alert.event || "Detection Alert")}</strong>
            <p>${escapeHTML(alert.object_name || "Object")}</p>
            <p>Severity: ${escapeHTML(alert.severity || "LOW")}</p>
        </div>
    `).join("");
}

function stopLiveCamera() {
    if (liveTimer) {
        clearInterval(liveTimer);
        liveTimer = null;
    }

    if (liveSocket) {
        liveSocket.close();
        liveSocket = null;
    }

    if (liveStream) {
        liveStream.getTracks().forEach(track => track.stop());
        liveStream = null;
    }

    if (liveVideo) {
        liveVideo.src = "";
cameraVideo.srcObject = null;
    }

    $("liveStatus").textContent = "Camera stopped.";
    $("liveIndicator").textContent = "● OFFLINE";
}

$("startLiveBtn").addEventListener("click", startLiveCamera);
$("stopLiveBtn").addEventListener("click", stopLiveCamera);


// INITIAL LOAD

refreshDashboard();
