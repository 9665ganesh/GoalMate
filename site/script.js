// ===============================
// USER STATE
// ===============================

// API base URL — empty when frontend is served by FastAPI (same origin)
// Change to "http://127.0.0.1:8080" if running frontend separately
const API_BASE_URL = "";
const STORAGE_KEY = "goalmateUser";
const LEGACY_STORAGE_KEY = "skillpathUser";

function saveUserState() {
    const { password, token, ...safeState } = state;
    localStorage.setItem(STORAGE_KEY, JSON.stringify(safeState));
    localStorage.removeItem(LEGACY_STORAGE_KEY);
}

function isAuthenticated() { return Boolean(state.authenticated || state.token); }
let pendingSignupPassword = "";

let state = {
    name: "",
    email: "",
    year: "",
    branch: "",
    target: "",
    targetCareer: "",
    skills: undefined,
    cvUploaded: false
};

let onboarding = {
    file: null,
    extractedSkills: [],
    processing: false
};

const loginScreen = document.getElementById("loginScreen");
const app = document.getElementById("app");
const authContent = document.getElementById("authContent");


// ===============================
// LOGIN / SIGNUP UI
// ===============================

function showAuth(type) {

    const loginTab = document.getElementById("loginTab");
    const signupTab = document.getElementById("signupTab");

    if (type === "login") {

        loginTab.classList.add("active");
        signupTab.classList.remove("active");

        authContent.innerHTML = `

            <div class="eyebrow">WELCOME BACK</div>

            <h2>Login to GoalMate</h2>

            <p>
                Continue your personalized learning and career journey.
            </p>

            <div class="field">
                <label>Email</label>

                <input
                    type="email"
                    id="loginEmail"
                    placeholder="Enter your email"
                >
            </div>

            <div class="field">
                <label>Password</label>

                <input
                    type="password"
                    id="loginPassword"
                    placeholder="Enter your password"
                >
            </div>

            <div style="
                display:flex;
                justify-content:space-between;
                align-items:center;
                margin-top:12px;
                font-size:9px;
            ">

                <label>
                    <input type="checkbox">
                    Remember me
                </label>

                <button
                    onclick="showToast('Password reset feature will be connected to backend')"
                    style="
                        background:none;
                        color:#6259e8;
                        font-size:9px;
                        font-weight:700;
                    "
                >
                    Forgot password?
                </button>

            </div>

            <button
                class="login-btn"
                onclick="loginUser()"
            >
                Login →
            </button>

            <p style="text-align:center;margin-top:18px">
                Don't have an account?
                <button
                    onclick="showAuth('signup')"
                    style="
                        background:none;
                        color:#6259e8;
                        font-weight:800;
                        font-size:10px;
                    "
                >
                    Sign Up
                </button>
            </p>

        `;

    } else {

        loginTab.classList.remove("active");
        signupTab.classList.add("active");

        authContent.innerHTML = `

            <div class="eyebrow">CREATE YOUR ACCOUNT</div>

            <h2>Start your journey 🚀</h2>

            <p>
                Tell us about yourself and we'll build your personalized roadmap.
            </p>

            <div class="field">

                <label>Full Name</label>

                <input
                    type="text"
                    id="signupName"
                    placeholder="Enter your full name"
                >

            </div>

            <div class="field">

                <label>Email</label>

                <input
                    type="email"
                    id="signupEmail"
                    placeholder="Enter your email"
                >

            </div>

            <div class="field">

                <label>Password</label>

                <input
                    type="password"
                    id="signupPassword"
                    placeholder="Create a password"
                >

            </div>

            <div class="field">

                <label>Confirm Password</label>

                <input
                    type="password"
                    id="signupConfirmPassword"
                    placeholder="Confirm your password"
                >

            </div>

            <button
                class="login-btn"
                onclick="startOnboarding()"
            >
                Continue →
            </button>

            <p style="text-align:center;margin-top:18px">

                Already have an account?

                <button
                    onclick="showAuth('login')"
                    style="
                        background:none;
                        color:#6259e8;
                        font-weight:800;
                        font-size:10px;
                    "
                >
                    Login
                </button>

            </p>

        `;
    }
}


// ===============================
// SIGN UP
// ===============================

function startOnboarding() {

    const name =
        document.getElementById("signupName").value.trim();

    const email =
        document.getElementById("signupEmail").value.trim();

    const password =
        document.getElementById("signupPassword").value;

    const confirmPassword =
        document.getElementById("signupConfirmPassword").value;


    // Validation

    if (!name) {
        showToast("Please enter your name");
        return;
    }

    if (!email) {
        showToast("Please enter your email");
        return;
    }

    if (!password) {
        showToast("Please create a password");
        return;
    }

    if (password.length < 12 || password.length > 128) {
        showToast("Use a password between 12 and 128 characters.");
        return;
    }

    if (password !== confirmPassword) {
        showToast("Passwords do not match");
        return;
    }


    // Save temporary user information

    state.name = name;
    state.email = email;
    pendingSignupPassword = password;


    // Move to academic information

    showAcademicForm();
}
// ===============================
// LOGOUT
// ===============================

async function logoutUser() {
    try { await fetch(API_BASE_URL + "/api/logout", { method: "POST", credentials: "same-origin", headers: authHeaders() }); } catch (_) { /* local sign-out still completes */ }
    clearLocalSession();
    showToast("You have been logged out successfully.");
}

function clearLocalSession() {
    localStorage.removeItem(STORAGE_KEY);
    localStorage.removeItem(LEGACY_STORAGE_KEY);
    pendingSignupPassword = "";
    state = { name: "", email: "", year: "", branch: "", target: "", targetCareer: "", skills: undefined, cvUploaded: false };
    onboarding = { file: null, extractedSkills: [], processing: false };
    profileCache = null;
    app.classList.add("hidden");
    loginScreen.classList.remove("hidden");
    showAuth("login");
    const sidebar = document.getElementById("sidebar");
    if (sidebar) sidebar.classList.remove("open");
    window.scrollTo({ top: 0, behavior: "instant" });
}

// ===============================
// ACADEMIC INFORMATION
// ===============================

function showAcademicForm() {

    authContent.innerHTML = `

        <div class="eyebrow">
            YOUR ACADEMIC PROFILE
        </div>

        <h2>Tell us about your studies.</h2>

        <p>
            This information helps us create the right roadmap for you.
        </p>


        <div class="field">

            <label>Engineering Year</label>

            <select id="signupYear">

                <option value="">
                    Select your year
                </option>

                <option value="1st Year">
                    1st Year
                </option>

                <option value="2nd Year">
                    2nd Year
                </option>

                <option value="3rd Year">
                    3rd Year
                </option>

                <option value="4th Year">
                    4th Year
                </option>

            </select>

        </div>


        <div class="field">

            <label>Engineering Branch</label>

            <select id="signupBranch">

                <option value="">
                    Select your branch
                </option>

                <option>Computer Science Engineering</option>
                <option>Computer Science Engineering (Artificial Intelligence)</option>
                <option>Computer Science Engineering (Artificial Intelligence & Machine Learning)</option>
                <option>Computer Science Engineering (Data Science)</option>
                <option>Computer Engineering</option>
                <option>Information Technology</option>
                <option>Artificial Intelligence & Machine Learning</option>
                <option>Artificial Intelligence & Data Science</option>
                <option>Data Science</option>

            </select>

        </div>


        <button
            class="login-btn"
            onclick="saveAcademicInfo()"
        >
            Continue →
        </button>

    `;
}


// ===============================
// SAVE ACADEMIC INFORMATION
// ===============================

function saveAcademicInfo() {

    const year =
        document.getElementById("signupYear").value;

    const branch =
        document.getElementById("signupBranch").value;


    if (!year) {

        showToast("Please select your year");

        return;
    }


    if (!branch) {

        showToast("Please select your branch");

        return;
    }


    state.year = year;

    state.branch = branch;


    showCareerForm();
}


// ===============================
// CAREER GOAL
// ===============================

async function loadCareerOptions() {
    let careerOptions = [
        "AI / ML Engineer", "Software Engineer", "Data Scientist",
        "Data Analyst", "Cybersecurity Engineer", "Cloud Engineer", "UI / UX Designer"
    ];
    try {
        const res = await fetch(API_BASE_URL + '/api/careers');
        if (res.ok) {
            const data = await res.json();
            if (data.careers && data.careers.length > 0) {
                careerOptions = data.careers;
            }
        }
    } catch (e) {
        console.warn("Could not load careers from backend, using defaults", e);
    }
    return careerOptions;
}

async function showCareerForm() {
    const careerOptions = await loadCareerOptions();
    const optionsHtml = careerOptions.map(c => `<option>${esc(c)}</option>`).join("");

    authContent.innerHTML = `

        <div class="eyebrow">
            CAREER DIRECTION
        </div>

        <h2>Where do you want to go?</h2>

        <p>
            Choose your target career. GoalMate will personalize
            your roadmap around this goal.
        </p>


        <div class="field">

            <label>Target Career</label>

            <select id="signupCareer">

                <option value="">
                    Select target career
                </option>

                ${optionsHtml}

            </select>

        </div>


        <button
            class="login-btn"
            onclick="completeSignup()"
        >
            Generate My Roadmap ✦
        </button>

    `;
}


// ===============================
// COMPLETE SIGNUP
// ===============================

async function completeSignup() {
    const career = document.getElementById("signupCareer").value;
    if (!career) { showToast("Please select your target career"); return; }
    state.target = career;
    state.targetCareer = career;
    showCvOnboarding();
}

// ===============================
// CV ONBOARDING
// ===============================

function onboardingDots(active) {
    return `<div class="step-dots" aria-label="Onboarding progress">${[1, 2, 3, 4].map(step => `<i class="${step <= active ? "active" : ""}"></i>`).join("")}</div>`;
}

function showCvOnboarding() {
    onboarding.processing = false;
    authContent.innerHTML = `
        ${onboardingDots(4)}
        <div class="eyebrow">PERSONALIZE YOUR ROADMAP</div>
        <h2>Personalize Your Roadmap</h2>
        <p>Upload your CV and we'll identify your existing skills to create a more personalized career roadmap.</p>
        <div class="onboarding-drop" id="onboardingDrop" role="button" tabindex="0" aria-label="Upload your CV">
            <div class="upload">↑</div>
            <h3>Drag &amp; drop your CV here</h3>
            <p>PDF, DOC or DOCX · Your file is used for skill discovery</p>
            <input id="onboardingCv" type="file" accept=".pdf,.doc,.docx,application/pdf,application/msword,application/vnd.openxmlformats-officedocument.wordprocessingml.document" hidden>
            <button type="button" class="btn secondary" id="chooseCvBtn">Upload CV</button>
            <div class="cv-file-name" id="cvFileName">No file selected</div>
            <div class="cv-processing" id="cvProcessing" aria-live="polite"></div>
        </div>
        <button class="login-btn" id="continueCvBtn" type="button" disabled>Continue →</button>
        <button class="onboarding-skip" type="button" onclick="skipCvOnboarding()">Skip for now</button>
    `;

    const drop = document.getElementById("onboardingDrop");
    const input = document.getElementById("onboardingCv");
    document.getElementById("chooseCvBtn").addEventListener("click", () => input.click());
    document.getElementById("continueCvBtn").addEventListener("click", continueFromCv);
    input.addEventListener("change", event => setOnboardingFile(event.target.files[0]));
    drop.addEventListener("dragover", event => { event.preventDefault(); drop.classList.add("dragging"); });
    drop.addEventListener("dragleave", () => drop.classList.remove("dragging"));
    drop.addEventListener("drop", event => {
        event.preventDefault();
        drop.classList.remove("dragging");
        setOnboardingFile(event.dataTransfer.files[0]);
    });
    drop.addEventListener("keydown", event => {
        if (event.key === "Enter" || event.key === " ") input.click();
    });
}

function setOnboardingFile(file) {
    if (!file) return;
    const ext = "." + file.name.split(".").pop().toLowerCase();
    if (![".pdf", ".doc", ".docx", ".txt"].includes(ext)) {
        showToast("Please upload a PDF, DOC, DOCX or TXT file");
        return;
    }
    onboarding.file = file;
    document.getElementById("cvFileName").textContent = file.name;
    document.getElementById("continueCvBtn").disabled = false;
    document.getElementById("cvProcessing").textContent = "Ready to process";
}

function normalizeExtractedSkills(skills) {
    const seen = new Set();
    return (skills || []).map(skill => {
        const name = (skill.name || skill.skill_name || "").trim();
        const key = name.toLowerCase();
        if (!name || seen.has(key)) return null;
        seen.add(key);
        return {
            name,
            source: "cv",
            status: "detected",
            proficiency: Number(skill.proficiency || 70),
            skill_id: skill.skill_id
        };
    }).filter(Boolean);
}

async function continueFromCv() {
    if (!onboarding.file || onboarding.processing) return;
    onboarding.processing = true;
    const button = document.getElementById("continueCvBtn");
    const status = document.getElementById("cvProcessing");
    button.disabled = true;
    button.textContent = "Processing CV...";
    status.textContent = "Reading your CV and identifying skills...";

    try {
        const formData = new FormData();
        formData.append("file", onboarding.file);
        formData.append("target_career", state.target || state.targetCareer || "AI/ML Engineer");
        const response = await fetch(API_BASE_URL + "/api/analyze_cv", { method: "POST", body: formData });
        if (!response.ok) {
            const errJson = await response.json().catch(() => ({}));
            throw new Error(errJson.detail || "CV analysis unavailable");
        }
        const data = await response.json();
        onboarding.extractedSkills = normalizeExtractedSkills(data.extracted_skills);
    } catch (error) {
        onboarding.extractedSkills = [];
        showToast("CV extraction warning: " + (error.message || "Failed to parse file."));
    }
    onboarding.processing = false;
    renderSkillExtraction();
}

function renderSkillExtraction() {
    authContent.innerHTML = `
        ${onboardingDots(5)}
        <div class="eyebrow">SKILL EXTRACTION</div>
        <h2>Skills detected from your CV</h2>
        <p>Review what we found. You can remove anything inaccurate or add a skill that was not detected.</p>
        <div class="detected-skills" id="detectedSkills">
            ${onboarding.extractedSkills.length ? onboarding.extractedSkills.map((skill, index) => `
                <div class="detected-skill ${skill.status === "added" ? "manual" : ""}">
                    <label><input type="checkbox" checked onchange="toggleExtractedSkill(${index}, this.checked)"><span>${skill.name}</span></label>
                    <small>${skill.status === "added" ? "Added by Student" : "Detected"}</small>
                    <button type="button" class="remove-skill" aria-label="Remove ${skill.name}" onclick="removeExtractedSkill(${index})">×</button>
                </div>
            `).join("") : `<div class="empty-skills">No skills were detected yet. Add skills you know below.</div>`}
        </div>
        <div class="add-skill-row">
            <input id="manualSkillName" type="text" placeholder="Add a skill (e.g. Git)">
            <button type="button" class="btn secondary" onclick="addManualSkill()">+ Add Skill</button>
        </div>
        <button class="login-btn" type="button" onclick="reviewOnboardingSkills()">Continue →</button>
    `;
}

function toggleExtractedSkill(index, checked) {
    if (onboarding.extractedSkills[index]) onboarding.extractedSkills[index].selected = checked;
}

function removeExtractedSkill(index) {
    onboarding.extractedSkills.splice(index, 1);
    renderSkillExtraction();
}

function addManualSkill() {
    const input = document.getElementById("manualSkillName");
    const name = input.value.trim();
    if (!name) { showToast("Enter a skill to add"); return; }
    if (onboarding.extractedSkills.some(skill => skill.name.toLowerCase() === name.toLowerCase())) {
        showToast("That skill is already listed");
        return;
    }
    onboarding.extractedSkills.push({ name, source: "manual", status: "added", proficiency: 0, selected: true });
    renderSkillExtraction();
}

function selectedOnboardingSkills() {
    return onboarding.extractedSkills.filter(skill => skill.selected !== false).map(skill => ({
        name: skill.name,
        source: skill.source,
        status: skill.status,
        proficiency: skill.proficiency || 0,
        skill_id: skill.skill_id
    }));
}

function reviewOnboardingSkills() {
    onboarding.extractedSkills = selectedOnboardingSkills();
    authContent.innerHTML = `
        ${onboardingDots(6)}
        <div class="eyebrow">CONFIRM YOUR PROFILE</div>
        <h2>Review Your Skills</h2>
        <p>We detected these skills from your CV. Please review them before continuing. You can add or remove skills.</p>
        <div class="review-skills">
            ${onboarding.extractedSkills.length ? onboarding.extractedSkills.map(skill => `<span class="review-skill"><b>${skill.name}</b><small>${skill.status === "added" ? "Added by Student" : "Detected"}</small></span>`).join("") : `<div class="empty-skills">No skills selected yet. You can add them later from My Skills.</div>`}
        </div>
        <div class="review-actions">
            <button class="btn secondary" type="button" onclick="renderSkillExtraction()">Edit Skills</button>
            <button class="login-btn" type="button" onclick="confirmOnboardingSkills()">Confirm Skills</button>
        </div>
    `;
}

function skipCvOnboarding() {
    state.skills = [];
    state.cvUploaded = false;
    persistProfileAndOpenDashboard();
}

async function confirmOnboardingSkills() {
    state.skills = onboarding.extractedSkills.map(skill => ({ ...skill }));
    state.cvUploaded = true;
    await persistProfileAndOpenDashboard();
}

async function persistProfileAndOpenDashboard() {
    const btn = document.querySelector(".review-actions .login-btn") || document.getElementById("continueCvBtn");
    if (btn) { btn.disabled = true; btn.textContent = "Creating account..."; }
    let accountCreated = false;
    try {
        const res = await fetch(API_BASE_URL + "/api/signup", {
            method: "POST",
            credentials: "same-origin",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ ...state, password: pendingSignupPassword, target: state.target })
        });
        if (!res.ok) {
            const err = await res.json().catch(() => ({}));
            throw new Error(err.detail || "Signup failed or email exists");
        }
        adoptAuthPayload(await res.json());
        pendingSignupPassword = "";
        accountCreated = true;
    } catch (error) {
        if (btn) { btn.disabled = false; btn.textContent = "Confirm Skills"; }
        showToast(error.message || "Could not create your account. Please try again.");
        return;
    }
    if (accountCreated) {
        try {
            await syncSkillsToBackend();
        } catch (error) {
            showToast("Skills saved locally, but recommendations could not be refreshed.");
        }
    }
    saveUserState();
    profileCache = null;
    openDashboard();
}

async function syncSkillsToBackend() {
    const skillsList = (Array.isArray(state.skills) ? state.skills : []).map(skill => ({
        name: skill.name || skill.skill_name,
        proficiency: Number(skill.proficiency || 0)
    }));
    if (isAuthenticated()) {
        const responseData = await apiMe("/api/me/skills", {
            method: "PUT",
            body: JSON.stringify({ skills: skillsList })
        });
        profileCache = applySavedSkills(responseData);
        return;
    }
    if (!state.id || !/^\d+$/.test(String(state.id))) return;
    throw new Error("Sign in is required before syncing skills.");
}


// ===============================
// OPEN DASHBOARD
// ===============================

function openDashboard() {
    loginScreen.classList.add("hidden");
    app.classList.remove("hidden");
    const firstName = state.name ? state.name.trim().split(/\s+/)[0] : "Student";
    const initials = state.name ? state.name.trim().split(/\s+/).slice(0, 2).map(p => p[0].toUpperCase()).join("") : "SP";
    const miniName = document.getElementById("miniName");
    const miniCourse = document.getElementById("miniCourse");
    const miniAvatar = document.getElementById("miniAvatar");
    const topAvatar = document.getElementById("topAvatar");
    if (miniName) miniName.textContent = state.name || "Student";
    if (miniCourse) miniCourse.textContent = `${state.branch || "Engineering"} · ${state.year || ""}`.replace(/ · $/, "");
    if (miniAvatar) miniAvatar.textContent = initials;
    if (topAvatar) topAvatar.textContent = initials;
    const syncSavedSkills = Array.isArray(state.skills) && isAuthenticated()
        ? syncSkillsToBackend().then(() => {
            profileCache = null;
            if (document.querySelector('.nav[data-page="dashboard"]')?.classList.contains("active")) go("dashboard");
        }).catch(error => console.warn("Could not sync saved skills", error))
        : Promise.resolve();
    updateNotificationBadges();
    go("dashboard");
    showToast(`Welcome to GoalMate, ${firstName}! ✦`);
    return syncSavedSkills;
}


// ===============================
// LOGIN
// ===============================

async function loginUser() {
    const email = document.getElementById("loginEmail").value.trim();
    const password = document.getElementById("loginPassword").value;

    if (!email || !password) { showToast("Please enter email and password"); return; }

    const btn = document.querySelector('.login-btn');
    if (btn) { btn.disabled = true; btn.textContent = 'Logging in...'; }

    try {
        const res = await fetch(API_BASE_URL + '/api/login', {
            method: 'POST',
            credentials: 'same-origin',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ email, password })
        });
        if (!res.ok) {
            const err = await res.json().catch(() => ({}));
            throw new Error(err.detail || "Invalid email or password");
        }
        const data = await res.json();
        const saved = JSON.parse(localStorage.getItem(STORAGE_KEY) || localStorage.getItem(LEGACY_STORAGE_KEY) || "null");
        const savedProfile = saved && saved.email === email ? saved : {};
        state = { ...savedProfile, ...state };
        adoptAuthPayload(data);
        profileCache = null;
        saveUserState();
        openDashboard();
    } catch (e) {
        showToast(e.message);
        if (btn) { btn.disabled = false; btn.textContent = 'Login →'; }
    }
}


// ===============================
// AUTO LOGIN
// ===============================

async function checkSavedUser() {
    const savedUser = localStorage.getItem(STORAGE_KEY) || localStorage.getItem(LEGACY_STORAGE_KEY);
    if (savedUser) {
        try { state = JSON.parse(savedUser) || state; }
        catch (_) { localStorage.removeItem(STORAGE_KEY); localStorage.removeItem(LEGACY_STORAGE_KEY); }
        state.target = state.target || state.targetCareer || "";
        state.targetCareer = state.targetCareer || state.target;
    }
    try {
        const response = await fetch(API_BASE_URL + "/api/me", {
            cache: "no-store",
            credentials: "same-origin",
            headers: state.token ? { Authorization: `Bearer ${state.token}` } : {}
        });
        if (!response.ok) throw new Error("Session expired");
        adoptAuthPayload(await response.json());
        state.authenticated = true;
        delete state.token;
        delete state.password;
        saveUserState();
        openDashboard();
        return true;
    } catch (_) {
        localStorage.removeItem(STORAGE_KEY);
        localStorage.removeItem(LEGACY_STORAGE_KEY);
        state = { name: "", email: "", year: "", branch: "", target: "", targetCareer: "", skills: undefined, cvUploaded: false };
        return false;
    }
}


const page = document.getElementById("page");
const toast = document.getElementById("toast");
const modal = document.getElementById("modal");
const box = document.getElementById("modalBox");


const stats = (a, b, c, d) => `<div class="card stat"><div class="stat-top"><span>${b}</span><div class="stat-icon">${a}</div></div><div class="stat-value">${c}</div><div class="green" style="font-size:8px;margin-top:4px">${d}</div></div>`;
const head = (t, s, l = "") => `<div class="card-head"><div><div class="card-title">${t}</div><div class="card-sub">${s || ""}</div></div>${l ? `<button class="link">${l}</button>` : ""}</div>`;
const bar = v => `<div class="bar"><i style="width:${v}%"></i></div>`;
const esc = value => String(value ?? "").replace(/[&<>"']/g, ch => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", "\"": "&quot;", "'": "&#39;" }[ch]));
const escAttr = value => esc(String(value || "").replace(/\s+/g, " "));
function shell(ey, t, s, a = "") { return `<div class="page-head"><div><div class="eyebrow">${ey}</div><h1 class="page-title">${t}</h1><p class="page-sub">${s}</p></div><div class="actions">${a}</div></div>` }

let profileCache = null;

function currentTarget() {
    return state.target || state.targetCareer || "";
}

function adoptAuthPayload(data) {
    const user = data?.user || {};
    state = {
        ...state,
        ...data,
        id: user.id ?? data.id ?? state.id,
        name: user.name ?? data.name ?? state.name,
        email: user.email ?? data.email ?? state.email,
        target: user.target ?? data.target ?? state.target,
        targetCareer: user.target ?? data.target ?? state.targetCareer,
        branch: user.branch ?? data.branch ?? state.branch,
        year: user.year ?? data.year ?? state.year,
        authenticated: Boolean(user.id ?? data.id ?? state.id),
        token: data.token
    };
}

function authHeaders(json = false) {
    return {
        ...(json ? { "Content-Type": "application/json" } : {}),
        ...(state.token ? { Authorization: `Bearer ${state.token}` } : {})
    };
}

async function apiMe(path, options = {}) {
    const response = await fetch(API_BASE_URL + path, {
        ...options,
        cache: options.cache || "no-store",
        credentials: "same-origin",
        headers: { ...authHeaders(!!options.body), ...(options.headers || {}) }
    });
    const data = await response.json().catch(() => ({}));
    if (response.status === 401) {
        clearLocalSession();
        showToast("Your session expired. Please log in again.");
        throw new Error("Your session expired. Please log in again.");
    }
    if (!response.ok) throw new Error(data.detail || "Could not update learning workspace");
    return data;
}

function applySavedSkills(profile) {
    const profileTarget = profile?.user?.resolved_target || profile?.user?.target || currentTarget();
    if (profileTarget) {
        state.target = profileTarget;
        state.targetCareer = profileTarget;
        saveUserState();
    }
    const sourceSkills = Array.isArray(profile?.skills) ? profile.skills : (Array.isArray(state.skills) ? state.skills : []);
    const savedSkills = sourceSkills.map(skill => ({
        ...skill,
        skill_name: skill.skill_name || skill.name,
        proficiency: Number(skill.proficiency || 0)
    })).filter(skill => skill.skill_name);
    const required = profile?.gap?.required_skills || [];
    const byId = new Map(savedSkills.filter(skill => skill.skill_id).map(skill => [String(skill.skill_id), skill]));
    const byName = new Map(savedSkills.map(skill => [skill.skill_name.toLowerCase(), skill]));
    const requiredWithStatus = required.map(skill => {
        const current = byId.get(String(skill.skill_id)) || byName.get(String(skill.skill_name).toLowerCase());
        const proficiency = Number(current?.proficiency || 0);
        return { ...skill, proficiency, possessed: proficiency >= 100, status: proficiency >= 100 ? "acquired" : proficiency > 0 ? "learning" : "missing" };
    });
    const matched = requiredWithStatus.filter(skill => skill.possessed);
    const unassessed = requiredWithStatus.filter(skill => !skill.possessed);
    const totalWeight = requiredWithStatus.reduce((sum, skill) => sum + Number(skill.importance || 1), 0);
    const matchedWeight = matched.reduce((sum, skill) => sum + Number(skill.importance || 1), 0);

    return {
        ...(profile || {}),
        user: { ...(profile?.user || {}), name: state.name, email: state.email, year: state.year, branch: state.branch, target: profileTarget, resolved_target: profileTarget },
        skills: savedSkills,
        gap: {
            ...(profile?.gap || {}),
            career: profileTarget,
            required_skills: requiredWithStatus,
            matched_skills: matched,
            missing_skills: unassessed,
            unassessed_skills: unassessed,
            match_percentage: totalWeight ? Math.round((matchedWeight / totalWeight) * 10000) / 100 : 0
        }
    };
}

async function loadProfile(force = false) {
    if (!state.id) return applySavedSkills({ user: state, gap: { required_skills: [] } });
    if (profileCache && !force) return profileCache;

    try {
        const data = await apiMe("/api/me/profile");
        profileCache = applySavedSkills(data);
        return profileCache;
    } catch (e) {
        console.warn("Using local profile data", e);
        profileCache = applySavedSkills({ user: state, gap: { required_skills: [] }, projects: [], resources: [], career_matches: [] });
        return profileCache;
    }
}

function skillRows(profile) {
    if (!profile || !profile.skills || !profile.skills.length) return [];
    return profile.skills.map(skill => ({ ...skill, proficiency: skill.proficiency || 0 }));
}

function missingRows(profile) {
    return profile?.gap?.missing_skills || [];
}

function readiness(profile) {
    return Math.round(profile?.gap?.match_percentage || 0);
}

function skillLearningLinks(skill) {
    if (!skill) return "";
    const video = skill.video_url ? `<a class="btn secondary" href="${esc(skill.video_url)}" target="_blank" rel="noopener noreferrer">Watch video</a>` : "";
    const docs = skill.documentation_url ? `<a class="btn secondary" href="${esc(skill.documentation_url)}" target="_blank" rel="noopener noreferrer">Read documentation</a>` : "";
    return video || docs ? `<div class="resource-actions skill-learning-links">${video}${docs}</div>` : "";
}

function firstName() {
    return state.name ? state.name.trim().split(/\s+/)[0] : "Student";
}

async function dashboard() {
    let d = null;
    try { if (isAuthenticated()) d = await apiMe('/api/me/dashboard'); }
    catch (error) { console.error('Dashboard fetch error:', error); }
    if (!d) {
        const profile = await loadProfile(true);
        const gaps = missingRows(profile);
        return shell("YOUR CAREER JOURNEY", "Welcome, " + firstName(), `${profile?.user?.resolved_target || currentTarget()} · Semester ${state.semester || state.year || "—"}`) + `<div class="card empty-state">Your personalized journey will appear after your account data loads.</div><div class="card">${head("Career readiness", "Your current match to the selected role")}<div class="careerbar"><i style="width:${readiness(profile)}%"></i></div><b>${readiness(profile)}%</b><p>${gaps.length} role skills still need attention.</p></div>`;
    }
    const journey = d.career_journey || {};
    const target = journey.target || d.student?.target || currentTarget() || "your target career";
    const stages = journey.stages || [];
    const focus = d.today?.focus_items || [];
    const suggestion = d.today?.suggestion;
    const activity = d.recent_activity || [];
    const projects = d.projects || [];
    const next = d.continue_learning || journey.next_step;
    const stageRows = stages.filter(x => x.status !== "completed").slice(0, 3);
    return shell("YOUR CAREER JOURNEY", "Welcome, " + firstName(), `${target} · Academic semester ${d.student?.current_semester || "—"}`, "<button class='btn secondary' onclick=\"go('roadmap')\">View journey</button>") + `
<div class="journey-dashboard">
<section class="journey-welcome"><div><span class="journey-kicker">YOUR CAREER JOURNEY</span><h2>${esc(target)}</h2><p>${next ? `Your next step is <b>${esc(next.title)}</b>. Every skill and project moves you closer to the role.` : "Your role path is ready. Pick a milestone and begin."}</p><button class="btn journey-cta" onclick="go('roadmap')">Open career roadmap <span>→</span></button></div><div class="journey-score"><span>Career journey</span><b>${Number(journey.overall_progress || 0)}%</b><div class="journey-track"><i style="width:${Math.max(0,Math.min(100,Number(journey.overall_progress||0)))}%"></i></div><small>Career readiness ${Number(journey.career_readiness || d.readiness || 0)}%</small></div></section>
<section class="journey-stats">${journeyStat("Skills mastered", journey.skills_mastered ?? d.skills_mastered ?? 0, "◇")}${journeyStat("Projects completed", journey.projects_completed ?? d.completed_projects ?? 0, "▧")}${journeyStat("Learning streak", `${d.learning_streak_days || 0} days`, "◷")}${journeyStat("Milestones complete", `${journey.milestones_completed || 0}/${journey.milestones_total || stages.length}`, "✓")}</section>
<div class="journey-dashboard-grid"><div class="journey-main-column">
<section class="card journey-card"><div class="journey-heading"><div><span class="journey-kicker">DO A LITTLE TODAY</span><h3>Today’s focus</h3></div><small>${d.today?.total_minutes || 0} min planned</small></div>${focus.length ? focus.slice(0,4).map(x=>`<label class="journey-focus-row"><input type="checkbox" ${x.status === "completed" ? "checked" : ""} onchange="completeDashboardFocus(${x.id}, this.checked)"><span><b>${esc(x.title)}</b><small>${esc(x.skill_name || "Career activity")} · ${x.duration || 30} min</small></span></label>`).join("") : suggestion ? `<div class="journey-next-row"><div><b>${esc(suggestion.title)}</b><small>${suggestion.duration || 30} min · Suggested next step</small></div><button class="btn primary" onclick="addFocusToToday('${esc(String(suggestion.title).replace(/'/g,"\\'"))}', ${suggestion.roadmap_item_id || "null"}, '${esc(String(suggestion.skill_name || suggestion.title).replace(/'/g,"\\'"))}')">Add to today</button></div>` : `<div class="journey-empty">No focus planned yet. Choose a skill or project from your roadmap.</div>`}</section>
<section class="card journey-card"><div class="journey-heading"><div><span class="journey-kicker">KEEP MOVING</span><h3>Continue learning</h3></div><button class="path-text-button" onclick="go('roadmap')">All milestones →</button></div>${next ? `<div class="journey-next-row"><div><b>${esc(next.title)}</b><small>${esc(next.type || "Next step")} · ${esc(next.status || "not started")}</small></div><button class="btn primary" onclick="${next.type === "project" ? (next.project_id ? `openProjectRecommendation('${esc(next.project_id)}')` : `go('projects')`) : next.item_id ? `startRoadmapItem(${next.item_id}, '${esc(String(next.skill_id || "").replace(/'/g,"\\'"))}', '${esc(String(next.title || "").replace(/'/g,"\\'"))}')` : `go('roadmap')`}">Continue</button></div>` : `<div class="journey-empty">Complete your remaining career skills to unlock the next step.</div>`}</section>
<section class="card journey-card"><div class="journey-heading"><div><span class="journey-kicker">YOUR PATH</span><h3>Upcoming milestones</h3></div><button class="path-text-button" onclick="go('roadmap')">View roadmap →</button></div>${stageRows.length ? stageRows.map((stage,i)=>`<div class="journey-milestone"><div class="journey-milestone-icon">${stage.status === "in_progress" ? "◉" : i+1}</div><div><b>${esc(stage.title)}</b><small>${esc(stage.description || "Career development stage")} · ${stage.completed_skills || 0}/${stage.total_skills || 0} skills</small><div class="journey-mini-track"><i style="width:${stage.progress || 0}%"></i></div></div><strong>${stage.progress || 0}%</strong></div>`).join("") : `<div class="journey-empty">Your milestones are complete. Explore advanced projects to keep growing.</div>`}</section>
</div><aside class="journey-side-column"><section class="card journey-card career-readiness-card"><span class="journey-kicker">ROLE MATCH</span><h3>Career readiness</h3><div class="readiness-number">${Number(journey.career_readiness || d.readiness || 0)}<small>%</small></div><div class="journey-mini-track"><i style="width:${journey.career_readiness || d.readiness || 0}%"></i></div><p>${d.skills_remaining || 0} required skills still to master for ${esc(target)}.</p><button class="btn secondary" onclick="go('skills')">Review skill gaps</button></section>
<section class="card journey-card"><div class="journey-heading"><div><span class="journey-kicker">BUILD PROOF</span><h3>Project progress</h3></div><button class="path-text-button" onclick="go('projects')">Projects →</button></div>${projects.length ? projects.slice(0,3).map(p=>`<div class="journey-project"><div><b>${esc(p.title)}</b><small>${esc(p.status || "recommended")}</small></div><div class="journey-mini-track"><i style="width:${p.progress || 0}%"></i></div></div>`).join("") : `<div class="journey-empty">Track a portfolio project to show how you apply your skills.</div>`}</section>
<section class="card journey-card"><div class="journey-heading"><div><span class="journey-kicker">RECENT ACTIVITY</span><h3>Your progress</h3></div></div>${activity.length ? activity.slice(0,4).map(a=>`<div class="journey-activity"><span>✓</span><div><b>${esc(a.title || a.resource_title || a.description || "Learning session")}</b><small>${esc(a.completed_at || a.date || "Activity saved")}</small></div></div>`).join("") : `<div class="journey-empty">Your learning sessions and completions will appear here.</div>`}</section></aside></div></div>`;
}

function journeyStat(label, value, icon) { return `<article class="journey-stat"><span class="journey-stat-icon">${icon}</span><div><small>${esc(label)}</small><b>${esc(String(value))}</b></div></article>`; }

async function addFocusToToday(title, roadmapItemId, skillName) {
    try { await apiMe('/api/me/daily-plan', { method: 'POST', body: JSON.stringify({ title, roadmap_item_id: roadmapItemId, skill_name: skillName, total_minutes: 30 }) }); showToast("Added to today's focus."); go('dashboard'); }
    catch (error) { showToast(error.message); }
}

async function completeDashboardFocus(id, checked) {
    try { await apiMe(`/api/me/daily-plan/items/${id}`, { method: 'PATCH', body: JSON.stringify({ status: checked ? 'completed' : 'not_started' }) }); go('dashboard'); }
    catch (error) { showToast(error.message); }
}

async function roadmap() {
    if (!isAuthenticated()) return shell("YOUR CAREER JOURNEY", "Career Roadmap", "Login is required to load your saved journey") + `<div class="card empty-state">Please login again so your progress can sync with the database.</div>`;
    let data;
    try { data = await apiMe("/api/me/roadmap"); }
    catch (error) { return shell("YOUR CAREER JOURNEY", "Career Roadmap", "Your saved, personalized plan") + `<div class="card empty-state">${esc(error.message)}</div>`; }
    const meta = data.roadmap || {}, journey = data.career_journey || {}, stages = journey.stages || [];
    const target = journey.target || meta.target_role_name || currentTarget();
    const next = journey.next_step;
    const displayedJourneyUrls = new Set();
    const stageMarkup = stages.map(stage => `<section class="journey-stage ${stage.status === "completed" ? "stage-complete" : stage.status === "in_progress" ? "stage-active" : ""}">
        <header class="journey-stage-header"><div class="journey-stage-number">${stage.status === "completed" ? "✓" : stage.order}</div><div class="journey-stage-title"><span>MILESTONE ${stage.order} · ${String(stage.status || "upcoming").replace(/_/g," ").toUpperCase()}</span><h3>${esc(stage.title)}</h3><p>${esc(stage.description || "")}</p></div><div class="journey-stage-percent">${stage.progress || 0}%</div></header>
        <div class="journey-stage-track"><i style="width:${Math.max(0,Math.min(100,stage.progress || 0))}%"></i></div>
        ${(stage.total_skills || stage.estimated_hours) ? `<div class="journey-stage-meta">${stage.completed_skills || 0}/${stage.total_skills || 0} skills mastered <span>·</span> ${stage.estimated_hours || 0} estimated learning hours</div>` : ""}
        ${stage.skills?.length ? `<div class="journey-skill-list">${stage.skills.map(skill=>journeySkillCard(skill, displayedJourneyUrls)).join("")}</div>` : ""}
        ${stage.projects?.length ? `<div class="journey-stage-projects"><h4>Related projects</h4>${stage.projects.slice(0,3).map(p=>`<div class="journey-recommended-project"><div><b>${esc(p.title)}</b><small>${esc(p.difficulty || "Project")} · ${esc(p.status || (p.is_tracked ? "Tracked" : "Recommended"))}</small></div><button class="btn secondary" onclick="${p.is_tracked ? `go('projects')` : `openProjectRecommendation('${esc(p.project_id || "")}')`}">${p.is_tracked ? "Open project" : "View project"}</button></div>`).join("")}</div>` : ""}
        ${stage.tasks?.length ? `<div class="journey-stage-tasks"><h4>Milestone activity</h4>${stage.tasks.slice(0,6).map(task=>`<div><span class="${task.status === "completed" ? "task-check-done" : ""}">${task.status === "completed" ? "✓" : "○"}</span><span>${esc(task.title)}</span>${task.project_title ? `<small>${esc(task.project_title)}</small>` : ""}</div>`).join("")}</div>` : ""}
    </section>`).join("");
    const recRows = (data.recommendations || []).filter(rec => !rec.added).slice(0,5).map(rec=>journeyRecommendationCard(rec, displayedJourneyUrls)).join("");
    return shell("YOUR CAREER JOURNEY", "Career Roadmap", `A flexible, milestone-based path to ${target}`, "<button class='btn secondary' onclick='recalculateRoadmap()'>↻ Refresh journey</button>") + `<div class="career-journey-page"><section class="roadmap-hero"><div class="roadmap-hero-main"><span class="roadmap-eyebrow">YOUR TARGET ROLE</span><h2>${esc(target)}</h2><p>${next ? `Your next step: ${esc(next.title)}. Learn at your own pace; your progress is saved.` : "Your journey is mapped around the skills and projects for this role."}</p><div class="roadmap-hero-progress"><div><span>Career journey progress</span><b>${journey.overall_progress || 0}%</b></div><div class="roadmap-hero-track"><i style="width:${journey.overall_progress || 0}%"></i></div></div>${next ? `<button class="roadmap-hero-cta" onclick="${next.type === "project" ? `go('projects')` : next.item_id ? `startRoadmapItem(${next.item_id}, '${esc(String(next.skill_id || "").replace(/'/g,"\\'"))}', '${esc(String(next.title || "").replace(/'/g,"\\'"))}')` : `go('learning')`}">Continue next step <span>→</span></button>` : ""}</div><div class="roadmap-hero-stats"><div><b>${journey.skills_mastered || 0}/${journey.skills_required || 0}</b><span>Skills mastered</span></div><div><b>${journey.projects_completed || 0}</b><span>Projects complete</span></div><div><b>${journey.milestones_completed || 0}/${journey.milestones_total || stages.length}</b><span>Milestones</span></div></div></section>
    <div class="journey-academic-context">Academic context <b>Semester ${data.roadmap?.current_semester || "—"}</b><span>Career progress is self-paced and does not depend on semester completion.</span></div>
    <div class="journey-roadmap-grid"><main><div class="journey-section-heading"><div><span class="journey-kicker">YOUR PERSONALIZED PLAN</span><h2>Career milestones</h2><p>Build skills, use the learning resources, then apply them in projects. Finish at your own pace.</p></div></div>${stageMarkup || `<div class="card journey-empty"><h3>Your career journey is ready to start</h3><p>Choose a target career to get relevant milestones and skills.</p><button class="btn primary" onclick="go('profile')">Set career goal</button></div>`}</main><aside class="card roadmap-recommendations-card"><div class="roadmap-section-heading"><div><span class="roadmap-eyebrow">RECOMMENDED NEXT</span><h2>For your journey</h2><p>Career-relevant additions based on your current skills.</p></div></div>${recRows || `<div class="roadmap-recommendation-empty">Your journey is up to date. Start a skill or project milestone when ready.</div>`}</aside></div></div>`;
}

function journeyRecommendationCard(rec, displayedUrls) {
    let resourceLink = "";
    if (rec.type === "resource") {
        const isVideo = String(rec.resource_id || "").toLowerCase().endsWith(":video");
        const url = isVideo ? rec.video_url : rec.documentation_url;
        const key = String(url || "").replace(/\/$/, "").toLowerCase();
        if (url && !displayedUrls.has(key)) {
            displayedUrls.add(key);
            const label = isVideo && rec.video_match_scope !== "skill" ? "Related topic tutorial" : isVideo ? `Watch ${esc(rec.video_title || "video")}` : "Documentation";
            const creator = isVideo && rec.video_creator ? ` · ${esc(rec.video_creator)}` : "";
            resourceLink = `<a class="btn secondary" href="${esc(url)}" target="_blank" rel="noopener noreferrer">${label}${creator}</a>`;
        }
    }
    return `<article class="path-recommendation"><div class="path-rec-icon">${rec.type === "project" ? "▧" : rec.type === "resource" ? "↗" : "◇"}</div><div class="path-rec-copy"><span>${esc(rec.type || "Recommended")}</span><b>${esc(rec.title)}</b><p>${esc(rec.reason || rec.description || "Recommended for your target career")}</p>${resourceLink ? `<div class="skill-learning-links">${resourceLink}</div>` : ""}</div><button class="path-add-button" onclick="addRecommendationToRoadmap(${rec.id})">＋</button></article>`;
}

function journeySkillCard(skill, displayedUrls) {
    const docUrl = String(skill.documentation_url || "");
    const videoUrl = String(skill.video_url || "");
    const showDoc = Boolean(docUrl && !displayedUrls.has(docUrl.replace(/\/$/, "").toLowerCase()));
    if (showDoc) displayedUrls.add(docUrl.replace(/\/$/, "").toLowerCase());
    const showVideo = Boolean(videoUrl && !displayedUrls.has(videoUrl.replace(/\/$/, "").toLowerCase()));
    if (showVideo) displayedUrls.add(videoUrl.replace(/\/$/, "").toLowerCase());
    const videoLabel = skill.video_match_scope === "skill" ? `Watch ${esc(skill.video_title || "skill tutorial")}` : `Related topic: ${esc(skill.video_title || "tutorial")}`;
    const resources = `${showDoc ? `<a class="btn secondary" href="${esc(docUrl)}" target="_blank" rel="noopener noreferrer">Documentation</a>` : ""}${showVideo ? `<a class="btn secondary" href="${esc(videoUrl)}" target="_blank" rel="noopener noreferrer">${videoLabel}${skill.video_creator ? ` · ${esc(skill.video_creator)}` : ""}</a>` : ""}${(docUrl && !showDoc) || (videoUrl && !showVideo) ? `<span class="journey-topic-video">Shared resource is linked under another skill</span>` : ""}`;
    return `<article class="journey-skill ${skill.status === "mastered" ? "skill-mastered" : skill.status === "learning" ? "skill-active" : ""}"><div class="journey-skill-heading"><div><b>${esc(skill.skill_name)}</b><small>${esc(skill.category || "Career skill")} · ${esc(skill.status || "missing")}</small></div><span>${skill.progress || 0}%</span></div><div class="journey-mini-track"><i style="width:${skill.progress || 0}%"></i></div><div class="journey-skill-actions">${resources}${skill.status !== "mastered" ? `<button class="btn primary" onclick="${skill.roadmap_item_id ? `startRoadmapItem(${skill.roadmap_item_id}, '${esc(String(skill.skill_id || "").replace(/'/g,"\\'"))}', '${esc(String(skill.skill_name || "").replace(/'/g,"\\'"))}')` : `go('learning')`}">${skill.status === "learning" ? "Continue learning" : "Start learning"}</button>${skill.roadmap_item_id ? `<button class="path-text-button" onclick="updateRoadmapItem(${skill.roadmap_item_id}, 'completed')">Mark mastered</button>` : ""}` : `<span class="journey-mastered-label">✓ Mastered</span>`}</div></article>`;
}

function semesterProgress(items) {
    if (!items.length) return 0;
    return Math.round(items.reduce((sum, item) => sum + Number(item.progress || 0), 0) / items.length);
}

async function addRecommendationToRoadmap(id) {
    try {
        await apiMe("/api/me/roadmap/items", { method: "POST", body: JSON.stringify({ title: "Recommendation", recommendation_id: id }) });
        showToast("Recommendation added to your saved roadmap.");
        go("roadmap");
    } catch (error) {
        showToast(error.message);
    }
}

async function updateRoadmapItem(id, status) {
    try {
        await apiMe(`/api/me/roadmap/items/${id}`, { method: "PATCH", body: JSON.stringify({ status }) });
        showToast("Roadmap progress saved.");
        go("roadmap");
    } catch (error) {
        showToast(error.message);
    }
}

let focusedLearningSkill = "";
let focusedRoadmapItemId = null;
let focusedRoadmapTitle = "";
let skillsFilter = "all";
let skillsSearch = "";
let skillsSort = "relevance";

async function startRoadmapItem(id, skillId = "", title = "") {
    try {
        await apiMe(`/api/me/roadmap/items/${id}`, { method: "PATCH", body: JSON.stringify({ status: "in_progress" }) });
        focusedLearningSkill = title || skillId || "";
        focusedRoadmapItemId = id;
        focusedRoadmapTitle = title || "Roadmap item";
        showToast("Resources opened for this roadmap item.");
        go("learning");
    } catch (error) {
        showToast(error.message);
    }
}

async function startRoadmapProject(id) {
    try {
        await apiMe(`/api/me/roadmap/items/${id}`, { method: "PATCH", body: JSON.stringify({ status: "in_progress" }) });
        showToast("Project step started. Open Projects to build and track it.");
        go("projects");
    } catch (error) {
        showToast(error.message);
    }
}

async function openProjectRecommendation(projectId) {
    if (!projectId) return go('projects');
    return manageRecommendedProject(projectId);
}

async function recalculateRoadmap() {
    try {
        await apiMe("/api/me/roadmap/recalculate", { method: "POST" });
        profileCache = null;
        showToast("Roadmap recalculated and saved.");
        go("roadmap");
    } catch (error) {
        showToast(error.message);
    }
}

async function skillsPage() {
    let profile;
    try {
        profile = isAuthenticated() ? applySavedSkills(await apiMe("/api/me/profile")) : await loadProfile(true);
        profileCache = profile;
    } catch (error) {
        return shell("SKILL INTELLIGENCE", "My Skills", "Track your skills against your target role", "<button class='btn secondary' onclick='refreshSkills()'>↻ Refresh</button>") + `<div class="card empty-state" role="alert">${esc(error.message || "Your skills could not be loaded.")} Please refresh to try again.</div>`;
    }
    const tracked = skillRows(profile);
    const required = profile?.gap?.required_skills || [];
    const target = profile?.user?.resolved_target || currentTarget() || "your target role";
    const trackedById = new Map(tracked.map(skill => [String(skill.skill_id), skill]));
    const trackedByName = new Map(tracked.map(skill => [String(skill.skill_name).toLowerCase(), skill]));
    const requiredSkills = [...new Map(required.map(skill => [String(skill.skill_id || skill.skill_name).toLowerCase(), skill])).values()];
    const roleSkills = requiredSkills.map(skill => {
        const current = trackedById.get(String(skill.skill_id)) || trackedByName.get(String(skill.skill_name).toLowerCase());
        const proficiency = Number(current?.proficiency || 0);
        const status = proficiency >= 100 ? "acquired" : proficiency > 0 ? "learning" : "missing";
        return { ...skill, proficiency, status, required: true, targetLevel: Math.min(100, Math.max(60, Math.round(Number(skill.importance || 3) * 20))) };
    });
    const requiredKeys = new Set(roleSkills.map(s => String(s.skill_id || s.skill_name).toLowerCase()));
    const extraSkills = tracked.filter(s => !requiredKeys.has(String(s.skill_id || s.skill_name).toLowerCase())).map(s => ({ ...s, status: Number(s.proficiency || 0) >= 100 ? "acquired" : Number(s.proficiency || 0) > 0 ? "learning" : "missing", required: false, importance: 0 }));
    const allSkills = [...roleSkills, ...extraSkills];
    const acquired = allSkills.filter(s => s.status === "acquired");
    const learning = allSkills.filter(s => s.status === "learning");
    const missing = roleSkills.filter(s => s.status === "missing");
    const recommendations = [...missing].sort((a, b) => {
        const foundation = s => /foundation|beginner|basic/i.test(String(s.stage || "") + " " + String(s.category || "") + " " + String(s.difficulty || "")) ? 1 : 0;
        const order = s => Number(s.path_order || 999999);
        return foundation(b) - foundation(a) || order(a) - order(b) || Number(b.importance || 0) - Number(a.importance || 0) || a.skill_name.localeCompare(b.skill_name);
    }).slice(0, 4);
    const skillCard = s => {
        const name = String(s.skill_name || "");
        const statusLabel = s.status === "acquired" ? "Acquired" : s.status === "learning" ? "Learning" : "Missing";
        const relevance = s.required ? `Required for ${esc(target)} · Priority ${Math.round(s.importance || 1)}` : "Additional profile skill";
        return `<article class="skill-card skill-compact" data-skill-name="${esc(name.toLowerCase())}" data-skill-status="${s.status}"><div class="skill-top"><h4>${esc(name)}</h4><span class="skill-status ${s.status}">${statusLabel}</span></div><div class="skill-relevance">${relevance}</div><div class="skill-foot"><span>${s.proficiency > 0 ? `${s.proficiency}% proficiency` : "Not started"}</span><span>${s.required ? `Target ${s.targetLevel}%` : "Profile"}</span></div>${bar(s.proficiency || 0)}<div class="resource-actions"><button class="btn secondary" onclick="openSkillDetails('${esc(String(s.skill_id || "").replace(/'/g, "\\'"))}', '${esc(name.replace(/'/g, "\\'"))}')">Details &amp; status</button></div></article>`;
    };
    const search = skillsSearch.trim().toLowerCase();
    let shown = allSkills.filter(s => (skillsFilter === "all" || s.status === skillsFilter) && (!search || s.skill_name.toLowerCase().includes(search)));
    shown.sort((a, b) => skillsSort === "name" ? a.skill_name.localeCompare(b.skill_name) : skillsSort === "proficiency" ? b.proficiency - a.proficiency || a.skill_name.localeCompare(b.skill_name) : Number(b.importance || 0) - Number(a.importance || 0) || a.skill_name.localeCompare(b.skill_name));
    const summary = (label, value, hint, color = "") => `<div class="card stat skills-stat"><div class="stat-top"><span>${label}</span><div class="stat-icon">◇</div></div><div class="stat-value ${color}">${value}</div><div class="green" style="font-size:8px;margin-top:4px">${hint}</div></div>`;
    const tabs = [["all", "All"], ["acquired", "Acquired"], ["learning", "Learning"], ["missing", "Missing"]].map(([key, label]) => `<button class="skill-tab ${skillsFilter === key ? "active" : ""}" onclick="setSkillsFilter('${key}')">${label}<span>${key === "all" ? allSkills.length : allSkills.filter(s => s.status === key).length}</span></button>`).join("");
    return shell("SKILL INTELLIGENCE", "My Skills", `Your skills and career gap for ${target}`, "<button class='btn secondary' onclick='refreshSkills()'>↻ Refresh</button><button class='btn primary' onclick='addProfileSkill()'>Add Skill</button>") + `
<div class="grid stats skills-summary">${summary("Total Skills", allSkills.length, "Tracked and role-required")}${summary("Acquired", acquired.length, "At 100% proficiency", "green")}${summary("Learning", learning.length, "Currently in progress")}${summary("Missing", missing.length, `Required for ${esc(target)}`)}</div>
<div class="card skills-gap-card"><div class="card-head"><div><div class="card-title">Target Role Skill Gap</div><div class="card-sub">${esc(target)} · ${roleSkills.length} required skills</div></div><strong class="skills-match">${Number(profile?.gap?.match_percentage || 0)}% match</strong></div><div class="skill-gap-summary"><span><b>${roleSkills.length}</b> Required</span><span><b>${roleSkills.filter(s => s.status === "acquired").length}</b> Acquired</span><span><b>${roleSkills.filter(s => s.status === "learning").length}</b> Learning</span><span><b>${roleSkills.filter(s => s.status === "missing").length}</b> Missing</span></div><div class="skill-gap-list">${roleSkills.slice().sort((a,b) => b.importance-a.importance || a.skill_name.localeCompare(b.skill_name)).map(s => `<button class="skill-gap-item" onclick="openSkillDetails('${esc(String(s.skill_id || "").replace(/'/g, "\\'"))}', '${esc(String(s.skill_name).replace(/'/g, "\\'"))}')"><span class="skill-gap-dot ${s.status}"></span><b>${esc(s.skill_name)}</b><small>${s.status === "acquired" ? "Acquired" : s.status === "learning" ? `${s.proficiency}% · Learning` : "Missing"} · Priority ${Math.round(s.importance || 1)}</small></button>`).join("") || `<div class="empty-state">No role skills found. Choose a target role in your profile to see its requirements.</div>`}</div></div>
<div class="skills-workspace"><section class="card skills-list-card"><div class="card-head"><div><div class="card-title">Your Skills</div><div class="card-sub">Filter and update status for your role skills and additional skills</div></div></div><div class="skills-controls"><div class="skill-tabs">${tabs}</div><input class="skill-search" type="search" placeholder="Search skills" value="${esc(skillsSearch)}" oninput="setSkillsSearch(this.value)"><select class="skill-sort" onchange="setSkillsSort(this.value)"><option value="relevance" ${skillsSort === "relevance" ? "selected" : ""}>Sort: career relevance</option><option value="name" ${skillsSort === "name" ? "selected" : ""}>Sort: name</option><option value="proficiency" ${skillsSort === "proficiency" ? "selected" : ""}>Sort: proficiency</option></select></div>${acquired.length === 0 ? `<div class="skills-empty-hint"><b>No acquired skills yet</b><span>Add the skills you already know, or use Details &amp; status to update proficiency as you learn. Recommendations and projects never mark skills acquired.</span><button class="btn secondary" onclick="addProfileSkill()">Add a skill</button></div>` : ""}<div class="skill-grid skill-grid-compact">${shown.map(skillCard).join("")}</div><div class="empty-state skills-filter-empty" ${shown.length ? "hidden" : ""}>${search ? "No skills match your search." : "No skills in this filter yet."}</div></section>
<aside class="card next-skills-card"><div class="card-head"><div><div class="card-title">Recommended Next Skills</div><div class="card-sub">Missing foundations and unmet learning path prerequisites first</div></div></div>${recommendations.map(s => `<div class="next-skill-item"><div><b>${esc(s.skill_name)}</b><small>${/foundation|beginner|basic/i.test(String(s.stage || "") + " " + String(s.difficulty || "") + " " + String(s.category || "")) ? `Foundation · ${esc(s.stage || "Start here")}` : s.stage ? `Next in path · ${esc(s.stage)}` : `Priority ${Math.round(s.importance || 1)} for ${esc(target)}`}</small>${skillLearningLinks(s)}</div><button class="btn secondary" onclick="focusSkillFromGap('${esc(String(s.skill_name).replace(/'/g, "\\'"))}')">Learn</button><button class="btn primary" onclick="manageProjectsForSkill('${esc(String(s.skill_name).replace(/'/g, "\\'"))}')">Manage &amp; Plan</button></div>`).join("") || `<div class="empty-state">All required role skills are acquired or in progress. Review your roadmap or explore a project.</div>`}<button class="btn secondary skills-roadmap-link" onclick="go('roadmap')">View learning roadmap</button></aside></div>`;
}

function setSkillsFilter(filter) { skillsFilter = filter; go("skills"); }
function setSkillsSort(sort) { skillsSort = sort; go("skills"); }
function setSkillsSearch(value) { skillsSearch = value.toLowerCase(); let visible = 0; document.querySelectorAll(".skill-card[data-skill-name]").forEach(card => { const show = (!skillsSearch || card.dataset.skillName.includes(skillsSearch)) && (skillsFilter === "all" || card.dataset.skillStatus === skillsFilter); card.hidden = !show; if (show) visible++; }); const empty = document.querySelector(".skills-list-card .skills-filter-empty"); if (empty) { empty.hidden = visible > 0; empty.textContent = skillsSearch ? "No skills match your search." : "No skills in this filter yet."; } }
async function refreshSkills() { profileCache = null; return go("skills"); }
function manageProjectsForSkill(skillName) { focusedLearningSkill = skillName; go("projects"); }

function focusSkillFromGap(skillName) {
    focusedLearningSkill = skillName;
    focusedRoadmapItemId = null;
    focusedRoadmapTitle = skillName;
    go("learning");
}

async function addProfileSkill() {
    const name = window.prompt("Add a skill to your profile");
    if (!name || !name.trim()) return;
    const current = Array.isArray(state.skills) ? state.skills : [];
    if (current.some(skill => (skill.name || skill.skill_name || "").toLowerCase() === name.trim().toLowerCase())) {
        showToast("That skill is already in your profile");
        return;
    }
    const previousSkills = [...current];
    state.skills = [...current, { name: name.trim(), source: "manual", status: "added", proficiency: 0 }];
    profileCache = null;
    try {
        await syncSkillsToBackend();
        saveUserState();
        if (isAuthenticated()) {
            try { await apiMe("/api/me/roadmap/recalculate", { method: "POST" }); }
            catch (error) { console.warn("Skill saved, roadmap refresh failed", error); }
            await updateNotificationBadges();
        }
        showToast("Skill added & target gaps recalculated.");
    } catch (error) {
        state.skills = previousSkills;
        profileCache = null;
        saveUserState();
        showToast(`Could not save skill: ${error.message}`);
    }
    go("skills");
}

async function setSkillProficiency(skillName, proficiency) {
    const profile = await loadProfile();
    const byName = new Map(skillRows(profile).map(skill => [String(skill.skill_name).toLowerCase(), { name: skill.skill_name, proficiency: skill.proficiency || 0 }]));
    byName.set(String(skillName).toLowerCase(), { name: skillName, proficiency });
    const previousSkills = Array.isArray(state.skills) ? [...state.skills] : [];
    state.skills = Array.from(byName.values());
    profileCache = null;
    try {
        await syncSkillsToBackend();
        saveUserState();
        if (isAuthenticated()) {
            try { await apiMe("/api/me/roadmap/recalculate", { method: "POST" }); }
            catch (error) { console.warn("Skill saved, roadmap refresh failed", error); }
            await updateNotificationBadges();
        }
        showToast("Skill status saved & roadmap recalculated.");
    } catch (error) {
        state.skills = previousSkills;
        profileCache = null;
        saveUserState();
        showToast(`Could not save skill status: ${error.message}`);
    }
    go("skills");
}

async function openSkillDetails(skillId, skillName) {
    try {
        const details = skillId ? await apiMe(`/api/skills/${skillId}`) : null;
        const resources = details?.resources || [];
        const projects = details?.projects || [];
        const proficiency = Number(details?.current_proficiency || skillRows(await loadProfile()).find(s => s.skill_name.toLowerCase() === skillName.toLowerCase())?.proficiency || 0);
        const currentStatus = proficiency >= 100 ? "Acquired" : proficiency > 0 ? "Learning" : "Missing / Not started";
        showModal(`<button class="close" onclick="closeModal()">×</button><div class="eyebrow">SKILL DETAIL</div><h2>${esc(skillName)}</h2><p>${esc(details?.skill?.description || "Skill details are based on your dataset and current target role.")}</p><div class="chips"><span class="chip">${currentStatus} · ${proficiency}%</span>${details?.gap ? `<span class="chip">Required priority ${details.gap.importance || 3} for ${esc(currentTarget())}</span>` : ""}</div>${skillLearningLinks(details?.skill)}<label class="skill-level-label" for="skillProficiency">Update proficiency</label><div class="skill-level-control"><input id="skillProficiency" type="range" min="0" max="100" step="10" value="${proficiency}" oninput="document.getElementById('skillProficiencyValue').textContent=this.value+'%'"/><b id="skillProficiencyValue">${proficiency}%</b></div><p class="skill-status-help">0% = Missing · 1–99% = Learning · 100% = Acquired</p><div class="resource-actions"><button class="btn secondary" onclick="closeModal();focusSkillFromGap('${esc(skillName.replace(/'/g, "\\'"))}')">Open learning roadmap</button><button class="btn primary" onclick="saveSkillProficiency('${esc(skillName.replace(/'/g, "\\'"))}')">Save status</button></div><h3 style="font-size:11px;margin-top:18px">Learning resources</h3>${resources.slice(0, 4).map(r => `<p><a href="${esc(r.url || r.documentation_url || "#")}" target="_blank" rel="noopener noreferrer">${esc(r.title || "Resource")}</a></p>`).join("") || `<div class="empty-state">No resources found for this skill.</div>`}<h3 style="font-size:11px;margin-top:18px">Related projects</h3>${projects.slice(0, 4).map(p => `<p>${esc(p.title || p.project_title || "Project")}</p>`).join("") || `<div class="empty-state">No matched projects found yet.</div>`}`);
    } catch (error) {
        const current = skillRows(await loadProfile()).find(s => s.skill_name.toLowerCase() === skillName.toLowerCase());
        const proficiency = Number(current?.proficiency || 0);
        showModal(`<button class="close" onclick="closeModal()">×</button><div class="eyebrow">SKILL DETAIL</div><h2>${esc(skillName)}</h2><p>This skill is in your profile but has no catalog entry. You can still update your proficiency here.</p><label class="skill-level-label" for="skillProficiency">Update proficiency</label><div class="skill-level-control"><input id="skillProficiency" type="range" min="0" max="100" step="10" value="${proficiency}" oninput="document.getElementById('skillProficiencyValue').textContent=this.value+'%'"/><b id="skillProficiencyValue">${proficiency}%</b></div><p class="skill-status-help">0% = Missing · 1–99% = Learning · 100% = Acquired</p><div class="resource-actions"><button class="btn secondary" onclick="closeModal();focusSkillFromGap('${esc(skillName.replace(/'/g, "\\'"))}')">Open learning roadmap</button><button class="btn primary" onclick="saveSkillProficiency('${esc(skillName.replace(/'/g, "\\'"))}')">Save status</button></div>`);
    }
}

async function saveSkillProficiency(skillName) {
    const value = Number(document.getElementById("skillProficiency")?.value || 0);
    closeModal();
    await setSkillProficiency(skillName, value);
}

async function projectsPage() {
    let profile;
    try { profile = await loadProfile(); }
    catch (error) { return shell("PROJECT LAB", "Projects", "Build, submit, and showcase career-focused work", "<button class='btn secondary' onclick='refreshProjects()'>↻ Refresh</button>") + `<div class="card empty-state" role="alert">${esc(error.message || "Your project workspace could not be loaded.")}</div>`; }
    plannerSkillCache = [...missingRows(profile).map(skill => skill.skill_name), ...skillRows(profile).map(skill => skill.skill_name)].filter(Boolean);

    let recommendations = [], userProjects = [], recommendationError = "", trackingError = "";
    if (isAuthenticated()) {
        const results = await Promise.allSettled([
            apiMe("/api/me/project-recommendations"),
            apiMe("/api/me/user-projects"),
        ]);
        if (results[0].status === "fulfilled") recommendations = results[0].value.projects || [];
        else recommendationError = results[0].reason?.message || "Recommendations could not be loaded.";
        if (results[1].status === "fulfilled") userProjects = results[1].value.projects || [];
        else trackingError = results[1].reason?.message || "Your saved projects could not be loaded.";
    }

    const safeLink = value => /^https?:\/\//i.test(String(value || "")) ? String(value) : "";
    const list = value => Array.isArray(value) ? value : String(value || "").split(/[;,]/).map(item => item.trim()).filter(Boolean);
    const searchValue = projectsSearchText || "";
    const recCards = recommendations.map(project => {
        const id = String(project.project_id || "");
        const title = project.title || project.project_title || "Project";
        const skills = list(project.skills_learned || project.skills || []);
        const match = project.matched_skills || "Relevant to your profile";
        const resources = (project.resources || []).slice(0, 2).map(resource => {
            const url = safeLink(resource.url || resource.documentation_url || resource.video_url);
            return url ? `<a class="project-resource-link" href="${escAttr(url)}" target="_blank" rel="noopener noreferrer">${esc(resource.title || resource.resource_title || resource.video_title || "Learning resource")} ↗</a>` : "";
        }).filter(Boolean).join("");
        const dataset = project.dataset_url_status !== "BROKEN_URL" ? safeLink(project.dataset_url) : "";
        const datasetAction = projectDatasetActionLabel(project, dataset);
        const search = [title, project.description, project.target_career, project.project_type, match, ...skills].join(" ").toLowerCase();
        return `<article class="card project-catalog-card project-recommendation-card" data-project-search="${escAttr(search)}" data-project-difficulty="${escAttr(project.difficulty || project.difficulty_level)}" data-project-id="${escAttr(id)}">
            <div class="project-card-top"><div><span class="project-category">${esc(project.project_type || project.target_career || "Career project")}</span><h3>${esc(title)}</h3></div><span class="difficulty-pill ${escAttr(String(project.difficulty || "").toLowerCase())}">${esc(project.difficulty || project.difficulty_level || "Project")}</span></div>
            <p class="project-card-description">${esc(project.description || "")}</p>
            <div class="project-reason"><b>Why this fits</b><span>${esc(project.recommendation_reason || `Supports ${profile.user?.resolved_target || "your target career"} through ${match}.`)}</span></div>
            <div class="project-card-meta"><span>◷ ${esc(project.estimated_days || Math.max(1, Math.round(Number(project.estimated_hours || 20) / 4)))} days · ${esc(project.estimated_hours || 20)} study hours</span><span>✦ ${esc(project.target_career || profile.user?.resolved_target || "Career aligned")}</span></div>
            <div class="project-skill-tags"><small>Skills required</small>${list(project.skills_required || []).slice(0, 4).map(skill => `<span class="chip required">${esc(typeof skill === "string" ? skill : skill.skill_name)}</span>`).join("") || `<span class="skill-tag-empty">See project brief</span>`}</div>
            <div class="project-skill-tags"><small>Skills you’ll develop</small>${skills.slice(0, 4).map(skill => `<span class="chip">${esc(typeof skill === "string" ? skill : skill.skill_name)}</span>`).join("")}${skills.length > 4 ? `<span class="chip">+${skills.length - 4}</span>` : ""}</div>
            ${project.missing_prerequisites?.length ? `<div class="project-prereq-note"><b>Review first:</b> ${esc(project.missing_prerequisites.join(", "))}</div>` : ""}
            ${dataset ? `<div class="project-dataset-card"><span class="project-dataset-icon">⇩</span><div class="project-dataset-copy"><small>DATASET / SOURCE FOR THIS PROJECT</small><b>${esc(project.dataset_name || "Project data")}</b>${project.dataset_url_status === "NEEDS_MANUAL_VERIFICATION" ? `<span class="project-dataset-note">May require registration or manual access.</span>` : ""}</div><a class="btn dataset-get-button" href="${escAttr(dataset)}" target="_blank" rel="noopener noreferrer">${esc(datasetAction)} <span aria-hidden="true">↗</span></a></div>` : ""}
            <div class="project-card-foot"><div class="project-card-links">${resources}</div><div class="resource-actions"><button class="btn secondary" onclick="openProjectDetails('${escAttr(id)}')">View project</button><button class="btn primary" onclick="manageRecommendedProject('${escAttr(id)}')">Add to My Projects</button></div></div>
        </article>`;
    }).join("");

    const statusLabel = project => project.display_status || ({ selected: "Selected", not_started: "Selected", in_progress: Number(project.progress) >= 100 ? "Ready to submit" : "In Progress", submitted: "Submitted", completed: "Completed", paused: "Paused", archived: "Archived" }[project.status] || "Selected");
    const mineCards = userProjects.map(project => {
        const status = project.status || "selected";
        const search = [project.title, project.description, project.target_skill, project.target_career, ...(project.technologies || [])].join(" ").toLowerCase();
        const actionButtons = status === "archived"
            ? `<button class="btn primary" onclick="updateTrackedProjectStatus(${project.id}, 'resume')">Resume project</button>`
            : status === "paused"
                ? `<button class="btn primary" onclick="updateTrackedProjectStatus(${project.id}, 'resume')">Resume</button><button class="btn secondary" onclick="updateTrackedProjectStatus(${project.id}, 'archived')">Archive</button>`
                : status === "completed"
                    ? `<button class="btn secondary" onclick="openProjectRoadmap(${project.id})">View portfolio</button><button class="btn secondary" onclick="updateTrackedProjectStatus(${project.id}, 'archived')">Archive</button>`
                    : status === "submitted"
                        ? `<button class="btn primary" onclick="completeSubmittedProject(${project.id})">Mark completed</button><button class="btn secondary" onclick="updateTrackedProjectStatus(${project.id}, 'archived')">Archive</button>`
                        : status === "selected"
                            ? `<button class="btn secondary" onclick="openProjectRoadmap(${project.id})">Workspace</button><button class="btn primary" onclick="updateTrackedProjectStatus(${project.id}, 'in_progress')">Start project</button><button class="btn secondary" onclick="updateTrackedProjectStatus(${project.id}, 'archived')">Archive</button>`
                            : `<button class="btn primary" onclick="openProjectRoadmap(${project.id})">Continue project</button><button class="btn secondary" onclick="updateTrackedProjectStatus(${project.id}, 'paused')">Pause</button><button class="btn secondary" onclick="updateTrackedProjectStatus(${project.id}, 'archived')">Archive</button>`;
        return `<article class="card project-catalog-card project-owned-card" data-project-search="${escAttr(search)}" data-project-status="${escAttr(status)}" data-project-difficulty="${escAttr(project.difficulty || "")}">
            <div class="project-card-top"><div><span class="project-category">${esc(project.target_career || project.target_skill || "Portfolio project")}</span><h3>${esc(project.title)}</h3></div><span class="status-badge ${escAttr(status)}">${esc(statusLabel(project))}</span></div>
            <p class="project-card-description">${esc(project.description || "Build and track your project milestones.")}</p>
            <div class="project-owned-progress"><div><span>${project.completed_milestones || 0} of ${project.total_milestones || 0} milestones</span><b>${Number(project.progress || 0)}%</b></div><div class="project-progress-track"><i style="width:${Math.max(0, Math.min(100, Number(project.progress || 0)))}%"></i></div></div>
            <div class="project-card-meta"><span>${esc(project.difficulty || "Project")}</span><span>${esc(project.estimated_hours || 20)} learning hours</span></div>
            ${status === "completed" ? `<div class="portfolio-evidence"><b>Portfolio submission</b>${project.github_url ? `<a href="${escAttr(project.github_url)}" target="_blank" rel="noopener noreferrer">GitHub repository ↗</a>` : ""}${project.demo_url ? `<a href="${escAttr(project.demo_url)}" target="_blank" rel="noopener noreferrer">Live demo ↗</a>` : ""}</div>` : ""}
            <div class="resource-actions project-owned-actions">${actionButtons}</div>
        </article>`;
    }).join("");

    const total = userProjects.length;
    const inProgress = userProjects.filter(project => project.status === "in_progress").length;
    const completed = userProjects.filter(project => project.status === "completed").length;
    const target = profile.user?.resolved_target || "your selected career";
    return shell("PROJECT BUILDER", "Projects", `Career-focused builds for ${target}`, "<button class='btn secondary' onclick='refreshProjects()'>↻ Refresh</button>") + `
        <section class="project-hero"><div><span class="project-category">YOUR CAREER, BUILT IN PUBLIC</span><h2>Turn your skills into proof.</h2><p>Choose a dataset-backed project for your target role, work through its milestones, then add the finished work to your portfolio.</p></div><div class="project-hero-target"><small>Target career</small><b>${esc(target)}</b><span>${missingRows(profile).length} skill gaps · ${skillRows(profile).length} skills tracked</span></div></section>
        <section class="project-overview-stats"><article><span>Total projects</span><b>${total}</b></article><article><span>In progress</span><b>${inProgress}</b></article><article><span>Completed portfolio</span><b>${completed}</b></article><article><span>Recommended for you</span><b>${recommendations.length}</b></article></section>
        <div class="projects-toolbar"><div class="project-view-tabs"><button class="${projectsView === "all" ? "active" : ""}" onclick="setProjectsView('all')">All</button><button class="${projectsView === "recommended" ? "active" : ""}" onclick="setProjectsView('recommended')">Recommended</button><button class="${projectsView === "mine" ? "active" : ""}" onclick="setProjectsView('mine')">My Projects</button><button class="${projectsView === "portfolio" ? "active" : ""}" onclick="setProjectsView('portfolio')">Portfolio</button><button class="${projectsView === "archived" ? "active" : ""}" onclick="setProjectsView('archived')">Archived</button></div><div class="project-filter-controls"><input type="search" placeholder="Search projects or skills" value="${escAttr(searchValue)}" oninput="setProjectsSearch(this.value)"><select onchange="setProjectsDifficulty(this.value)"><option value="all">All difficulties</option><option value="beginner" ${projectsDifficulty === "beginner" ? "selected" : ""}>Beginner</option><option value="intermediate" ${projectsDifficulty === "intermediate" ? "selected" : ""}>Intermediate</option><option value="advanced" ${projectsDifficulty === "advanced" ? "selected" : ""}>Advanced</option></select></div></div>
        <section class="projects-section projects-recommendations-section"><div class="projects-section-heading"><div><span class="project-category">PERSONALIZED MATCHES</span><h2>Recommended for You</h2><p>Matched to ${esc(target)}, current skill gaps, and project prerequisites.</p></div><span class="project-section-count">${recommendations.length} projects</span></div>${recommendationError ? `<div class="card empty-state" role="alert">${esc(recommendationError)} <button class="btn secondary" onclick="refreshProjects()">Try again</button></div>` : recCards ? `<div class="project-builder-grid">${recCards}</div><div class="project-filter-empty card empty-state" hidden>No recommended projects match these filters.</div>` : `<div class="card project-empty-state"><div class="project-empty-icon">✦</div><h3>No new project matches yet</h3><p>Update your target career or skill progress. Projects already selected are kept in My Projects.</p><button class="btn secondary" onclick="go('skills')">Review skills</button></div>`}</section>
        <section class="projects-section projects-mine-section"><div class="projects-section-heading"><div><span class="project-category">YOUR WORKSPACE</span><h2>My Projects</h2><p>Saved projects, active work, and completed portfolio submissions stay connected to your account.</p></div><span class="project-section-count">${total} projects</span></div>${trackingError ? `<div class="card empty-state" role="alert">${esc(trackingError)}</div>` : mineCards ? `<div class="project-builder-grid">${mineCards}</div><div class="project-filter-empty card empty-state" hidden>No saved projects match this view and filters.</div>` : `<div class="card project-empty-state"><div class="project-empty-icon">↗</div><h3>Your portfolio starts here</h3><p>Add a recommended project to get a personalized workspace and milestone plan. Your progress will be saved to your account.</p><button class="btn primary" onclick="setProjectsView('recommended')">Explore recommendations</button></div>`}</section>`;
}

function projectDatasetActionLabel(project, url = project?.dataset_url || "") {
    const value = `${project?.dataset_name || ""} ${project?.project_type || ""} ${url}`.toLowerCase();
    if (/\.(zip|csv|json|parquet)(?:$|[?#])/.test(url.toLowerCase())) return "Download dataset";
    if (/\bapi\b|public rest/.test(value)) return "Open data API";
    if (/scrape|crawler|practice site/.test(value)) return "Open practice source";
    return "Get dataset";
}

let projectsSearchText = "";
let projectsDifficulty = "all";
let projectsView = "all";
function applyProjectsFilters() {
    const search = projectsSearchText.trim().toLowerCase();
    const recommendationSection = document.querySelector(".projects-recommendations-section");
    const mineSection = document.querySelector(".projects-mine-section");
    if (recommendationSection) recommendationSection.hidden = projectsView === "mine" || projectsView === "portfolio" || projectsView === "archived";
    if (mineSection) mineSection.hidden = projectsView === "recommended";
    document.querySelectorAll(".project-catalog-card").forEach(card => {
        const cardStatus = card.dataset.projectStatus || "recommended";
        const isArchived = cardStatus === "archived";
        const belongs = (projectsView === "all" && !isArchived) || (projectsView === "recommended" && card.classList.contains("project-recommendation-card")) || (projectsView === "mine" && card.classList.contains("project-owned-card") && !isArchived) || (projectsView === "portfolio" && cardStatus === "completed") || (projectsView === "archived" && isArchived);
        const difficultyMatch = projectsDifficulty === "all" || (card.dataset.projectDifficulty || "").toLowerCase() === projectsDifficulty;
        const searchMatch = !search || (card.dataset.projectSearch || "").includes(search);
        card.hidden = !(belongs && difficultyMatch && searchMatch);
    });
    document.querySelectorAll(".projects-section").forEach(section => {
        const visible = [...section.querySelectorAll(".project-catalog-card")].some(card => !card.hidden);
        const empty = section.querySelector(".project-filter-empty");
        if (empty) empty.hidden = visible;
    });
}
function setProjectsView(view) { projectsView = view; go("projects"); }
function setProjectsSearch(value) { projectsSearchText = value; applyProjectsFilters(); }
function setProjectsDifficulty(value) { projectsDifficulty = value; applyProjectsFilters(); }

function openProjectDetails(projectId) {
    apiMe(`/api/me/project-recommendations/${encodeURIComponent(projectId)}`).then(project => {
        const skills = Array.isArray(project.skills_learned) ? project.skills_learned : [];
        const requirements = Array.isArray(project.skills_required) ? project.skills_required : [];
        const resources = (project.resources || []).map(resource => {
            const url = resource.url || resource.documentation_url || resource.video_url;
            if (!/^https?:\/\//i.test(String(url || ""))) return "";
            return `<a class="project-resource-link" href="${esc(url)}" target="_blank" rel="noopener noreferrer">${esc(resource.title || resource.resource_title || resource.video_title || "Learning resource")} ↗</a>`;
        }).filter(Boolean).join("");
        const datasetUrl = project.dataset_url_status !== "BROKEN_URL" ? project.dataset_url : "";
        const datasetAction = projectDatasetActionLabel(project, datasetUrl);
        const stages = (project.milestones || []).map((stage, index) => `<li><b>${index + 1}. ${esc(stage.title)}</b><span>${esc(stage.expected_output || stage.description || "")}</span></li>`).join("");
        showModal(`<div class="project-detail-workspace"><button class="close" onclick="closeModal()">×</button><span class="project-category">${esc(project.target_career || project.project_type || "CAREER PROJECT")}</span><h2>${esc(project.title || project.project_title)}</h2><p class="project-detail-lede">${esc(project.description || "")}</p><div class="project-detail-badges"><span class="difficulty-pill ${escAttr(String(project.difficulty || "").toLowerCase())}">${esc(project.difficulty || "Intermediate")}</span><span>${esc(project.estimated_days || 0)} days · ${esc(project.estimated_hours || 20)} focused hours</span></div>
            <section><h3>Project objective</h3><p>${esc(project.expected_outcome || project.description || "Build a working project that demonstrates your target-role skills.")}</p></section>
            <section><h3>Problem statement</h3><p>${esc(project.problem_statement || project.description || "")}</p></section>
            <section><h3>Tools and technologies</h3><p>${esc(project.tools_and_technologies || project.technologies_str || "See project requirements")}</p></section>
            <section><h3>Prerequisite skills</h3><p>${esc(project.prerequisites || "No prerequisites listed")}</p>${project.missing_prerequisites?.length ? `<div class="project-prereq-note">Consider reviewing first: ${esc(project.missing_prerequisites.join(", "))}</div>` : `<div class="project-prereq-ready">Your current skill profile is ready for these prerequisites.</div>`}</section>
            <section><h3>Skills required</h3><div class="project-skill-tags">${requirements.map(item => `<span class="chip required">${esc(typeof item === "string" ? item : item.skill_name)}</span>`).join("") || `<span class="skill-tag-empty">No separate required-skill list</span>`}</div></section>
            <section><h3>Skills you’ll develop</h3><div class="project-skill-tags">${skills.map(skill => `<span class="chip">${esc(typeof skill === "string" ? skill : skill.skill_name)}</span>`).join("") || `<span class="chip">${esc(project.matched_skills || "Project skills")}</span>`}</div></section>
            ${datasetUrl && /^https?:\/\//i.test(datasetUrl) ? `<section class="project-dataset-callout"><span class="project-category">DATASET / SOURCE FOR THIS PROJECT</span><h3>${esc(project.dataset_name || "Project data")}</h3><a class="btn primary dataset-get-button" href="${esc(datasetUrl)}" target="_blank" rel="noopener noreferrer">${esc(datasetAction)} ↗</a>${project.dataset_url_status === "NEEDS_MANUAL_VERIFICATION" ? `<small class="project-dataset-note">This source page may require registration or manual access.</small>` : `<p>Open this source to get the data needed for the project milestones.</p>`}</section>` : ""}
            <section><h3>Learning resources</h3><div class="project-detail-resources">${resources || `<p>There are no linked resources for these project skills yet. Open the Learning Hub for related material.</p><button class="btn secondary" onclick="closeModal();go('learning')">Open Learning Hub</button>`}</div></section>
            <section><h3>Project milestones</h3><ol class="project-detail-milestones">${stages || `<li>Milestone details will appear when you add the project.</li>`}</ol></section>
            <div class="resource-actions project-detail-actions"><button class="btn secondary" onclick="closeModal()">Close</button><button class="btn primary" onclick="closeModal();manageRecommendedProject('${escAttr(String(project.project_id))}')">Add to My Projects</button></div></div>`);
    }).catch(error => showToast(error.message || "Project details could not be loaded."));
}

async function updateTrackedProjectStatus(projectId, status) {
    try {
        await apiMe(`/api/me/user-projects/${projectId}`, { method: "PATCH", body: JSON.stringify({ status }) });
        showToast(status === "archived" ? "Project archived. Your milestones are saved." : status === "paused" ? "Project paused. Your progress is saved." : "Project resumed.");
        await go("projects");
    } catch (error) { showToast(error.message || "Project status could not be updated."); }
}

async function completeSubmittedProject(projectId) {
    try {
        await apiMe(`/api/me/user-projects/${projectId}`, { method: "PATCH", body: JSON.stringify({ status: "completed" }) });
        showToast("Project added to your completed portfolio.");
        await go("projects");
    } catch (error) { showToast(error.message || "Complete the milestones and submit your repository first."); }
}

async function submitProjectPortfolio(projectId) {
    const github_url = document.getElementById("projectGithubUrl")?.value.trim() || "";
    const demo_url = document.getElementById("projectDemoUrl")?.value.trim() || "";
    const description = document.getElementById("projectSubmissionDescription")?.value.trim() || "";
    const screenshot_urls = (document.getElementById("projectScreenshotUrls")?.value || "").split(/\r?\n/).map(value => value.trim()).filter(Boolean);
    const technologies = (document.getElementById("projectTechnologies")?.value || "").split(",").map(value => value.trim()).filter(Boolean);
    try {
        await apiMe(`/api/me/user-projects/${projectId}/submit`, { method: "POST", body: JSON.stringify({ github_url, demo_url, description, screenshot_urls, technologies }) });
        showToast("Portfolio evidence submitted. Confirm completion when you’re ready.");
        await openProjectRoadmap(projectId);
    } catch (error) { showToast(error.message || "Portfolio submission could not be saved."); }
}

async function manageRecommendedProject(projectId) {
    try {
        showToast("Preparing your project plan...");
        const tracked = await apiMe(`/api/me/project-recommendations/${projectId}/track`, {
            method: "POST",
            body: JSON.stringify({ project_id: projectId, status: "saved" })
        });
        closeModal();
        await openProjectRoadmap(tracked.id);
    } catch (error) {
        showToast(error.message || "Could not prepare this project plan");
    }
}
const milestoneNoteTimers = new Map();
const milestoneNoteValues = new Map();
const milestoneNoteRequests = new Map();

async function openProjectRoadmap(projectId) {
    try {
        showToast("Loading project plan...");
        const project = await apiMe(`/api/me/user-projects/${projectId}/roadmap`);
        const milestones = project.milestones || [];
        const statusLabel = status => ({ completed: "Completed", submitted: "Submitted", archived: "Archived", paused: "Paused", selected: "Selected", not_started: "Not Started", in_progress: "In Progress" }[status] || "Not Started");
        const milestoneHtml = milestones.length ? milestones.map((m, index) => {
            const instructions = (m.instructions || []).map(step => `<li>${esc(step)}</li>`).join("");
            const criteria = (m.completion_criteria || []).map(item => `<li>${esc(item)}</li>`).join("");
            return `<section class="milestone-box ${m.status}" id="milestone-box-${m.id}">
                <div class="milestone-header"><div><b>${index + 1}. ${esc(m.title)}</b><small>${esc(m.objective || m.description || "")}</small></div><span class="status-badge ${m.status}" id="milestone-status-${m.id}">${statusLabel(m.status)}</span></div>
                <p style="font-size:10px;line-height:1.55;color:var(--muted)">${esc(m.description || "")}</p>
                <div class="milestone-detail"><b>Step-by-step instructions</b><ol>${instructions || `<li>${esc(m.description || m.objective || m.title)}</li>`}</ol></div>
                <div class="milestone-detail"><b>Expected output</b><p>${esc(m.expected_output || "A working project artifact that meets the completion criteria below.")}</p></div>
                <div class="milestone-detail"><b>Completion criteria</b><ul>${criteria || `<li>Deliverable is complete and checked against the objective.</li>`}</ul></div>
                <label class="milestone-notes-label" for="milestone-notes-${m.id}">Progress notes <small>Optional · saved automatically</small></label>
                <textarea id="milestone-notes-${m.id}" class="milestone-notes" rows="3" placeholder="Record decisions, blockers, or evidence…" oninput="queueMilestoneNotes(${m.id}, ${project.id}, this.value)">${esc(m.notes || "")}</textarea>
                <div class="resource-actions milestone-actions"><button class="btn secondary" onclick="updateMilestone(${m.id}, ${project.id}, 'not_done')">Mark not done</button><button class="btn primary" onclick="updateMilestone(${m.id}, ${project.id}, 'completed')">Mark as done</button></div>
            </section>`;
        }).join("") : `<div class="card empty-state">No milestones are saved for this project yet. Refresh the Projects page to try generating its plan again.</div>`;
        const progressValue = project.progress || 0;
        const completed = project.completed_milestones || 0;
        const total = project.total_milestones || milestones.length;
        const statusClass = project.status || "not_started";
        const allMilestonesDone = total > 0 && completed === total;
        const sourceLink = /^https?:\/\//i.test(String(project.dataset_url || "")) ? project.dataset_url : "";
        const datasetAction = projectDatasetActionLabel(project, sourceLink);
        const learningResources = (project.resources || []).map(resource => {
            const url = resource.url || resource.documentation_url || resource.video_url;
            return /^https?:\/\//i.test(String(url || "")) ? `<a class="project-resource-link" href="${esc(url)}" target="_blank" rel="noopener noreferrer">${esc(resource.title || resource.resource_title || resource.video_title || "Learning resource")} ↗</a>` : "";
        }).filter(Boolean).join("");
        const portfolioPanel = project.status === "completed"
            ? `<section class="portfolio-submission-panel"><span class="project-category">COMPLETED PORTFOLIO</span><h3>Your submitted work</h3><div class="portfolio-evidence"><a href="${esc(project.github_url || "#")}" target="_blank" rel="noopener noreferrer">GitHub repository ↗</a>${project.demo_url ? `<a href="${esc(project.demo_url)}" target="_blank" rel="noopener noreferrer">Live demo ↗</a>` : ""}${(project.screenshot_urls || []).map((url, index) => `<a href="${esc(url)}" target="_blank" rel="noopener noreferrer">Screenshot ${index + 1} ↗</a>`).join("")}</div><p>${esc(project.submission_description || "")}</p></section>`
            : project.status === "submitted"
                ? `<section class="portfolio-submission-panel"><span class="project-category">SUBMISSION SAVED</span><h3>Ready to complete your portfolio entry</h3><p>All milestones and your repository link are saved. Mark this project completed when you’re ready.</p><button class="btn primary" onclick="completeSubmittedProject(${project.id})">Mark project completed</button></section>`
                : allMilestonesDone
                    ? `<section class="portfolio-submission-panel"><span class="project-category">PORTFOLIO SUBMISSION</span><h3>Submit your finished work</h3><p>Every milestone is complete. Add your repository so this project can move into your portfolio.</p><div class="project-submission-form"><label>GitHub repository URL<input id="projectGithubUrl" type="url" required placeholder="https://github.com/you/project" value="${esc(project.github_url || "")}"></label><label>Live demo URL <small>(optional)</small><input id="projectDemoUrl" type="url" placeholder="https://your-demo.example" value="${esc(project.demo_url || "")}"></label><label>Project description<textarea id="projectSubmissionDescription" rows="3" placeholder="What did you build and learn?">${esc(project.submission_description || "")}</textarea></label><label>Technologies used<input id="projectTechnologies" type="text" value="${esc((project.technologies || []).join(", "))}" placeholder="Python, FastAPI, PostgreSQL"></label><label>Screenshot links <small>(optional, one URL per line)</small><textarea id="projectScreenshotUrls" rows="2" placeholder="https://…">${esc((project.screenshot_urls || []).join("\n"))}</textarea></label><button class="btn primary" onclick="submitProjectPortfolio(${project.id})">Submit to portfolio</button></div></section>`
                    : `<section class="portfolio-submission-panel portfolio-submit-locked"><span class="project-category">PORTFOLIO SUBMISSION</span><h3>Finish the milestones to submit</h3><p>Complete all ${total} milestones to add your repository and publish this project to your portfolio.</p></section>`;
        showModal(`<div class="project-roadmap-modal">
            <button class="close" onclick="closeModal()">×</button>
            <div class="eyebrow">PROJECT WORKSPACE</div>
            <div class="project-workspace-title"><div><h2>${esc(project.title)}</h2><small>${esc(project.target_career || project.target_skill || "Career project")}${project.start_date ? ` · Selected ${esc(project.start_date)}` : ""}</small></div><span class="status-badge ${statusClass}" id="project-status-badge">${statusLabel(statusClass)}</span></div>
            <p class="project-detail-lede">${esc(project.description || "")}</p>
            <div class="project-specs-grid"><div><small>Difficulty</small><b>${esc(project.difficulty || "Intermediate")}</b></div><div><small>Estimated duration</small><b>${esc(project.estimated_hours || 20)} hours · ${esc(Math.max(1, Math.round(Number(project.estimated_hours || 20) / 4)))} days</b></div><div><small>Project type</small><b>${esc(project.project_type || "Career portfolio")}</b></div></div>
            <div class="project-overview-grid"><section class="milestone-detail"><b>Objective</b><p>${esc(project.expected_outcome || project.description || "")}</p></section><section class="milestone-detail"><b>Problem statement</b><p>${esc(project.problem_statement || project.description || "")}</p></section></div>
            <div class="project-overview-grid"><section class="milestone-detail"><b>Tools and technologies</b><p>${esc(project.tools_and_technologies || (project.technologies || []).join(", "))}</p></section><section class="milestone-detail"><b>Prerequisite skills</b><p>${esc(project.prerequisites || "No prerequisites listed")}</p></section></div>
            <div class="milestone-detail"><b>Skills developed</b><div class="chips">${(project.required_skills || []).map(skill => `<span class="chip">${esc(skill.skill_name || skill)}</span>`).join("") || `<span class="chip">${esc(project.target_skill || "Project skills")}</span>`}</div></div>
            ${sourceLink ? `<div class="project-dataset-callout"><span class="project-category">DATASET / SOURCE FOR THIS PROJECT</span><b>${esc(project.dataset_name || "Project dataset")}</b><a class="btn primary dataset-get-button" href="${esc(sourceLink)}" target="_blank" rel="noopener noreferrer">${esc(datasetAction)} ↗</a>${project.dataset_url_status === "NEEDS_MANUAL_VERIFICATION" ? `<small class="project-dataset-note">This source page may require registration or manual access.</small>` : `<p>Open this source to get the data needed for the project milestones.</p>`}</div>` : ""}
            <div class="milestone-detail"><b>Learning resources</b><div class="project-detail-resources">${learningResources || `<span>Open the Learning Hub to explore resources for these skills.</span>`}</div></div>
            <div class="milestone-sequence"><b>Project milestones</b><span>Progress is calculated from completed milestones.</span></div>
            <div class="project-progress-panel"><div><b id="project-progress-value">${progressValue}%</b><span id="project-milestone-count">${completed} of ${total} milestones completed</span></div><div class="bar"><i id="project-progress-bar" style="width:${progressValue}%"></i></div></div>
            <div class="milestone-container">${milestoneHtml}</div>
            ${portfolioPanel}
        </div>`);
    } catch (error) {
        showToast(error.message || "Failed to load project plan");
    }
}

function queueMilestoneNotes(milestoneId, projectId, notes) {
    milestoneNoteValues.set(milestoneId, { projectId, notes });
    clearTimeout(milestoneNoteTimers.get(milestoneId));
    milestoneNoteTimers.set(milestoneId, setTimeout(() => saveMilestoneNotes(milestoneId).catch(() => {}), 650));
}

function renderMilestoneProgress(result, milestoneId) {
    const labels = { not_started: "Not Started", in_progress: "In Progress", completed: "Completed" };
    const milestoneBadge = document.getElementById(`milestone-status-${milestoneId}`);
    const milestoneBox = document.getElementById(`milestone-box-${milestoneId}`);
    if (milestoneBadge) { milestoneBadge.className = `status-badge ${result.status}`; milestoneBadge.textContent = labels[result.status] || "Not Started"; }
    if (milestoneBox) milestoneBox.className = `milestone-box ${result.status}`;
    const projectBadge = document.getElementById("project-status-badge");
    if (projectBadge) { projectBadge.className = `status-badge ${result.project_status}`; projectBadge.textContent = labels[result.project_status] || "Not Started"; }
    const percentage = document.getElementById("project-progress-value");
    if (percentage) percentage.textContent = `${result.project_progress}%`;
    const barElement = document.getElementById("project-progress-bar");
    if (barElement) barElement.style.width = `${result.project_progress}%`;
    const count = document.getElementById("project-milestone-count");
    if (count) count.textContent = `${result.completed_milestones} of ${result.total_milestones} milestones completed`;
}

async function saveMilestoneNotes(milestoneId) {
    const pending = milestoneNoteValues.get(milestoneId);
    const previousRequest = milestoneNoteRequests.get(milestoneId);
    if (!pending) return previousRequest;
    clearTimeout(milestoneNoteTimers.get(milestoneId));
    milestoneNoteTimers.delete(milestoneId);
    milestoneNoteValues.delete(milestoneId);
    const request = (async () => {
        if (previousRequest) await previousRequest;
        const result = await apiMe(`/api/me/project-milestones/${milestoneId}`, { method: "PATCH", body: JSON.stringify({ notes: pending.notes }) });
        renderMilestoneProgress(result, milestoneId);
        return result;
    })();
    milestoneNoteRequests.set(milestoneId, request);
    try {
        await request;
    } catch (error) {
        showToast(error.message || "Could not save milestone notes");
        throw error;
    } finally {
        if (milestoneNoteRequests.get(milestoneId) === request) milestoneNoteRequests.delete(milestoneId);
    }
}

async function updateMilestone(milestoneId, projectId, status) {
    try {
        await saveMilestoneNotes(milestoneId);
        const result = await apiMe(`/api/me/project-milestones/${milestoneId}`, { method: "PATCH", body: JSON.stringify({ status }) });
        await openProjectRoadmap(projectId);
        if (result.project_status === "completed") {
            showToast(`🎉 Congratulations! You completed ${result.project?.title || "your project"}. Roadmap progress is updated.`);
        } else {
            showToast(status === "completed" ? "Milestone marked done. Roadmap progress is updated." : "Milestone marked not done. Roadmap progress is updated.");
        }
    } catch (error) {
        showToast(error.message || "Could not update milestone");
    }
}
async function deleteUserProjectConfirm(projectId) {
    if (!confirm("Archive this project? Your milestone progress and portfolio details will be preserved.")) {
        return;
    }
    try {
        await apiMe(`/api/me/user-projects/${projectId}`, { method: "DELETE" });
        showToast("Project archived. Your saved progress is preserved.");
        go("projects");
    } catch (error) {
        showToast(error.message || "Failed to remove project");
    }
}

async function learning() {
    return learnhub();
}

async function progress() {
    if (isAuthenticated()) return achievements();
    return shell("ANALYTICS", "Your Progress", "See how consistently you're moving toward your career goal") + `<div class="grid stats">${stats("◔", "Roadmap Complete", "42%", "↑ 8% this month")}${stats("◷", "Learning Hours", "34.5h", "↑ 6.2h this week")}${stats("✓", "Tasks Completed", "38", "12 this month")}${stats("🔥", "Current Streak", "7 days", "Keep going!")}</div><div class="grid two" style="margin-top:15px"><div class="card">${head("Weekly learning activity", "Hours spent learning")}<div class="chart">${[35, 55, 40, 78, 62, 90, 47].map((v, i) => `<div class="col"><i style="height:${v}%"></i><span>${"MTWTFSS"[i]}</span></div>`).join("")}</div></div><div class="card">${head("Semester progress", "8-semester journey")}${[["Sem 1", 100], ["Sem 2", 100], ["Sem 3", 58], ["Sem 4", 0], ["Sem 5", 0]].map(x => `<div style="margin:13px 0"><div style="display:flex;justify-content:space-between;font-size:8px;margin-bottom:5px">${x[0]}<b>${x[1]}%</b></div>${bar(x[1])}</div>`).join("")}</div></div>`
}

async function career() {
    const profile = await loadProfile(true);
    const gaps = missingRows(profile);
    const confirmed = skillRows(profile);
    const required = profile?.gap?.required_skills || [];
    const matches = profile?.career_matches || [];
    const target = profile?.user?.resolved_target || currentTarget();
    return shell("CAREER INTELLIGENCE", "Career Readiness", "Understand your skill gaps and what employers expect", "<button class='btn primary' onclick='profileCache=null;go(\"career\")'>✦ Analyze</button>") + `<div class="career-grid"><div class="card career-dark">${head("TARGET CAREER", target)}<div class="score">${readiness(profile)}%</div><div class="careerbar"><i style="width:${readiness(profile)}%"></i></div><p style="font-size:8px;color:#c1c5d4">${gaps[0] ? `Review ${gaps[0].skill_name} next.` : "Keep adding evidence of your skills."}</p></div><div class="card">${head("Career matches", "Based on your current profile")}${matches.map(x => `<div class="career-match"><div class="match-icon">↗</div><div><h4>${x.career}</h4><small>Skill profile match</small></div><span class="match-score">${Math.round(x.match_percentage)}%</span></div>`).join("")}</div></div><div class="grid two" style="margin-top:15px"><div class="card">${head("Skills You Have", confirmed.length + " confirmed skills")}${confirmed.length ? `<div class="chips">${confirmed.map(skill => `<span class="chip" style="background:#e8f8f0;color:#16865c">✓ ${skill.skill_name}</span>`).join("")}</div>` : `<div class="empty-state">Not assessed yet</div>`}</div><div class="card">${head("Skills Required", "For " + target)}<div class="chips">${required.map(skill => `<span class="chip ${skill.possessed ? "" : "not-assessed-chip"}">${skill.skill_name}${skill.possessed ? " ✓" : " · Not assessed"}</span>`).join("")}</div></div></div><div class="grid two" style="margin-top:15px"><div class="card">${head("Skill gap analysis", "Required skills compared with your confirmed skills")}${gaps.slice(0, 5).map((x, i) => `<div class="gap"><i class="gap-dot ${i > 1 ? "o" : ""}"></i><div><b>${x.skill_name}</b><small>Not assessed · review when ready</small></div><button class="link" style="margin-left:auto" onclick="go('skills')">Review →</button></div>`).join("") || `<div class="gap"><i class="gap-dot o"></i><div><b>No unassessed skills</b><small>Move into project work and interview practice</small></div></div>`}</div><div class="card">${head("Recommended sequence", "Personalized next steps")}${gaps.slice(0, 4).map((x, i) => `<div class="road ${i === 0 ? "current" : ""}"><div class="road-dot">${i + 1}</div><div><strong>Review ${x.skill_name}</strong><p>Not assessed yet for ${target}.</p></div></div>`).join("") || `<div class="road current"><div class="road-dot">1</div><div><strong>Build a portfolio project</strong><p>Turn your readiness into proof.</p></div></div>`}</div></div>`
}

let cvData = null;

function renderCV() {
    if (!cvData) {
        return shell("CAREER TOOL", "CV Analyzer", "Compare your resume against your target career and discover missing skills") + `<div class="grid cv-grid"><div class="card"><div class="drop"><div class="upload">↑</div><h3>Upload your CV</h3><p>PDF or DOCX • We'll analyze skills, projects and career alignment.</p><input id="cv" type="file" accept=".pdf,.doc,.docx,.txt" hidden onchange="handleCVUpload(event)"><button class="btn primary" onclick="document.getElementById('cv').click()">Choose file</button></div></div><div class="card">${head("CV score", "Analysis Pending")}<div style="text-align:center;font-size:12px;color:var(--muted);padding:30px">Upload your CV to see your score and missing skills.</div></div></div>`;
    }

    const { target_career, extracted_skills, skill_gap, recommended_resources, recommended_projects } = cvData;
    const pct = Math.round(skill_gap.match_percentage || 0);

    return shell("CAREER TOOL", "CV Analyzer", "Compare your resume against your target career and discover missing skills") + `<div class="grid cv-grid"><div class="card"><div class="drop"><div class="upload">↑</div><h3>Upload your CV</h3><p>PDF or DOCX • We'll analyze skills, projects and career alignment.</p><input id="cv" type="file" accept=".pdf,.doc,.docx,.txt" hidden onchange="handleCVUpload(event)"><button class="btn primary" onclick="document.getElementById('cv').click()">Upload another CV</button></div></div><div class="card">${head("CV score", target_career + " Analysis")}<div class="score-ring" style="background:conic-gradient(var(--p) ${pct}%,#e8e9f0 0)"><span>${pct}%</span></div><div style="text-align:center;font-size:8px;color:var(--muted)">Based on ${skill_gap.career}</div>${[["Skills detected", extracted_skills.length], ["Recommended projects", recommended_projects.length], ["Missing career skills", skill_gap.missing_skills.length]].map(x => `<div class="setting"><div><b>${x[0]}</b></div><b>${x[1]}</b></div>`).join("")}</div></div><div class="grid two" style="margin-top:15px"><div class="card">${head("Detected skills", "From your CV")}<div class="chips">${extracted_skills.map(x => `<span class="chip" style="background:#e8f8f0;color:#16865c">✓ ${x.skill_name}</span>`).join("")}</div></div><div class="card">${head("Missing for your target", "Career comparison")}<div class="chips">${skill_gap.missing_skills.map(x => `<span class="chip" style="background:#fff0ef;color:#d34c48">+ ${x.skill_name}</span>`).join("")}</div></div></div><div class="grid two" style="margin-top:15px"><div class="card">${head("Recommended Projects", "Matched to gaps")}<div class="chips" style="display:flex;flex-direction:column;gap:10px">${recommended_projects.slice(0, 3).map(p => `<div class="card project-tile" style="box-shadow:none;border:1px solid var(--line);padding:10px"><h4>${p.title || p.project_title || 'Project'}</h4><p style="font-size:10px">${p.description || ''}</p><div class="chips" style="margin-top:5px"><span class="chip">${p.matched_skills || ''}</span></div></div>`).join("")}</div></div><div class="card">${head("Learning Resources", "Matched to missing career skills")}<div style="display:flex;flex-direction:column;gap:10px">${recommended_resources.map(r => `<div class="card" style="box-shadow:none;border:1px solid var(--line);padding:10px"><h4>${r.skill_name || r.title}</h4><p>${r.category || ""}</p>${r.content_type === "documentation" ? `<p><a href="${r.documentation_url || r.url}" target="_blank" rel="noopener noreferrer">Official documentation →</a></p>` : `<p>${r.video_title || r.title} · ${r.video_creator || ""}${r.video_match_scope === "topic" ? " · Broader topic tutorial" : r.video_match_scope === "skill" ? " · Skill specific" : ""}</p><a class="btn secondary" href="${r.video_url || r.url}" target="_blank" rel="noopener noreferrer">Watch Video</a>`}</div>`).join("")}</div></div></div>`;
}

function cv() {
    return renderCV();
}

async function handleCVUpload(event) {
    const file = event.target.files[0];
    if (!file) return;

    // Validate file type
    const validTypes = ['.pdf', '.doc', '.docx', '.txt'];
    const ext = '.' + file.name.split('.').pop().toLowerCase();
    if (!validTypes.includes(ext)) {
        showToast("Unsupported file type. Please upload PDF, DOCX or TXT.");
        return;
    }

    showToast("Analyzing CV... Please wait.");

    // Disable the upload button while processing
    const uploadBtn = document.querySelector('.drop .btn');
    if (uploadBtn) { uploadBtn.disabled = true; uploadBtn.textContent = 'Analyzing...'; }

    const formData = new FormData();
    formData.append("file", file);
    formData.append("target_career", state.target || "AI/ML Engineer");

    try {
        const response = await fetch(API_BASE_URL + "/api/analyze_cv", {
            method: "POST",
            body: formData
        });

        if (!response.ok) {
            const err = await response.json().catch(() => ({}));
            throw new Error(err.detail || "Failed to analyze CV");
        }

        cvData = await response.json();
        const detected = normalizeExtractedSkills(cvData.extracted_skills);
        if (detected.length) {
            const existing = Array.isArray(state.skills) ? state.skills : [];
            const byName = new Map(existing.map(skill => [String(skill.name || skill.skill_name || "").toLowerCase(), skill]));
            detected.forEach(skill => byName.set(skill.name.toLowerCase(), skill));
            state.skills = Array.from(byName.values());
            state.cvUploaded = true;
            saveUserState();
            if (isAuthenticated() || /^\d+$/.test(String(state.id || ""))) {
                try {
                    await syncSkillsToBackend();
                    profileCache = null;
                } catch (syncError) {
                    console.warn("Could not sync CV skills", syncError);
                    showToast("CV skills detected, but profile sync failed.");
                }
            }
        }
        showToast("✓ Analysis complete!");

        // Refresh the page
        go('cv');
    } catch (err) {
        showToast("Error: " + err.message);
        console.error(err);
        if (uploadBtn) { uploadBtn.disabled = false; uploadBtn.textContent = 'Choose file'; }
    }
}


let notificationBadgeRequest = null;
function updateNotificationBadges() {
    if (!isAuthenticated()) return;
    if (notificationBadgeRequest) return notificationBadgeRequest;
    notificationBadgeRequest = (async () => {
        try {
            const data = await apiMe("/api/me/notifications");
            const count = data.unread || 0;
            const b1 = document.getElementById("notifBadge");
            const b2 = document.getElementById("topNotifBadge");
            if (b1) {
                b1.textContent = count > 0 ? count : "";
                b1.style.display = count > 0 ? "inline-block" : "none";
            }
            if (b2) {
                b2.textContent = count > 0 ? count : "";
                b2.style.display = count > 0 ? "inline-block" : "none";
            }
            return data;
        } catch (e) {
            console.warn("Could not update notifications badge", e);
        } finally {
            notificationBadgeRequest = null;
        }
    })();
    return notificationBadgeRequest;
}

async function markNotificationRead(id) {
    try {
        await apiMe(`/api/me/notifications/${id}/read`, { method: "PATCH" });
        await updateNotificationBadges();
        go("notifications");
    } catch (e) {
        showToast(e.message);
    }
}

async function markAllNotificationsRead() {
    try {
        await apiMe("/api/me/notifications/read-all", { method: "POST" });
        showToast("All notifications marked as read.");
        await updateNotificationBadges();
        go("notifications");
    } catch (e) {
        showToast(e.message);
    }
}

async function notifications() {
    if (!isAuthenticated()) {
        return shell("UPDATES", "Notifications", "Real-time updates from your roadmap and skill tracking") +
            `<div class="card empty-state">Login is required to view your live notification updates.</div>`;
    }
    let notifData = { items: [], unread: 0 };
    try {
        notifData = await apiMe("/api/me/notifications");
        updateNotificationBadges();
    } catch (e) {
        console.error(e);
    }
    const items = notifData.items || [];
    const unread = notifData.unread || 0;

    const notifRows = items.map(n => {
        const icon = n.notification_type === "skills" ? "🎯" : n.notification_type === "project" ? "🚀" : n.notification_type === "career" ? "↗" : "✦";
        const readStyle = n.is_read ? "" : "style='background:#f4f3ff;border-left:3px solid var(--p);'";
        const dateStr = n.created_at ? new Date(n.created_at).toLocaleString() : "Just now";
        return `<div class="setting" ${readStyle} onclick="markNotificationRead(${n.id})" style="cursor:pointer;padding:12px;margin-bottom:6px;border-radius:10px">
            <div>
                <b>${icon} ${esc(n.title)} ${n.is_read ? "" : "<span class='chip' style='background:var(--p);color:#fff;font-size:7px;margin-left:5px'>NEW</span>"}</b>
                <p style="margin-top:4px;font-size:9px;color:var(--text)">${esc(n.message)}</p>
            </div>
            <small style="color:var(--muted);white-space:nowrap">${dateStr}</small>
        </div>`;
    }).join("");

    const actionBtn = unread > 0 ? `<button class='btn primary' onclick='markAllNotificationsRead()'>Mark all read</button>` : `<button class='btn secondary' onclick='profileCache=null;go("notifications")'>↻ Refresh</button>`;

    return shell("UPDATES", "Notifications", `${unread} unread activity updates`, actionBtn) +
        `<div class="card">${notifRows || `<div class="empty-state">No notifications yet. Updates appear in real time as you complete tasks, update skills, or recalculate your roadmap.</div>`}</div>`;
}
async function profile() {
    const learningProfile = await loadProfile();
    const tracked = skillRows(learningProfile);
    const initials = state.name ? state.name.trim().split(/\s+/).slice(0, 2).map(p => p[0].toUpperCase()).join("") : "SP";
    return shell("ACCOUNT", "Profile", "Your student profile and learning preferences", "<button class='btn primary' onclick='openEditProfile()'>Edit Profile</button><button class='btn secondary' onclick='go(\"skills\")'>Manage Skills</button>") +
        `<div class="card">
            <div class="profile">
                <div class="large-avatar">${initials}</div>
                <div>
                    <h2>${esc(state.name || "Student")}</h2>
                    <p>${esc(state.branch || "Engineering")} · ${esc(state.year || "")}</p>
                    <div class="chips">
                        <span class="chip">${esc(currentTarget() || "Target not selected")}</span>
                        <span class="chip">${state.cvUploaded ? "CV assessed" : "Skills not assessed yet"}</span>
                    </div>
                </div>
            </div>
            <div class="grid two" style="margin-top:25px">
                <div>
                    ${head("Academic information")}
                    <div class="setting"><div><b>Branch</b><p>${esc(state.branch || "Not provided")}</p></div></div>
                    <div class="setting"><div><b>Year</b><p>${esc(state.year || "Not provided")}</p></div></div>
                </div>
                <div>
                    ${head("Career preference")}
                    <div class="setting"><div><b>Target career</b><p>${esc(currentTarget() || "Not provided")}</p></div></div>
                    <div class="setting"><div><b>Confirmed skills</b><p>${tracked.length ? esc(tracked.map(skill => skill.skill_name).join(", ")) : "Not assessed yet"}</p></div></div>
                </div>
            </div>
            <div class="profile-note">${tracked.length ? "Your confirmed skills are used to personalize your roadmap." : "Complete your skill profile later to improve your recommendations."}</div>
        </div>`;
}

async function openEditProfile() {
    const careers = await loadCareerOptions();
    const selectedTarget = currentTarget();
    const careerOptions = careers.map(c => `<option value="${esc(c)}" ${c === selectedTarget ? "selected" : ""}>${esc(c)}</option>`).join("");
    showModal(`<button class="close" onclick="closeModal()">×</button>
        <div class="eyebrow">EDIT PROFILE</div>
        <h2>Edit profile</h2>
        <p>Changing the target career recalculates skills, roadmap items, learning resources and project recommendations.</p>
        <div class="field"><label>Name</label><input id="editName" value="${esc(state.name || "")}" placeholder="Your name"></div>
        <div class="field"><label>Branch</label><input id="editBranch" value="${esc(state.branch || "")}" placeholder="e.g. Computer Science Engineering"></div>
        <div class="field"><label>Year</label><input id="editYear" value="${esc(state.year || "")}" placeholder="e.g. Third year"></div>
        <div class="field"><label>Target career</label><select id="editTarget"><option value="">Select target career</option>${careerOptions}</select></div>
        <button class="login-btn" onclick="saveProfileEdit()">Save and recalculate</button>`);
}

async function saveProfileEdit() {
    const target = document.getElementById("editTarget")?.value || "";
    if (!target) {
        showToast("Please select your target career");
        return;
    }
    const previousTarget = currentTarget();
    const payload = {
        name: document.getElementById("editName")?.value.trim() || state.name,
        branch: document.getElementById("editBranch")?.value.trim() || "",
        year: document.getElementById("editYear")?.value.trim() || "",
        target_career: target
    };
    try {
        let updatedProfile = null;
        if (isAuthenticated()) {
            updatedProfile = await apiMe("/api/me/profile", { method: "PUT", body: JSON.stringify(payload) });
        }
        state.name = payload.name;
        state.branch = payload.branch;
        state.year = payload.year;
        state.target = updatedProfile?.user?.resolved_target || target;
        state.targetCareer = state.target;
        saveUserState();
        profileCache = null;
        if (isAuthenticated() && target !== previousTarget) {
            await updateNotificationBadges();
        }
        closeModal();
        showToast(target !== previousTarget ? "Profile saved and recommendations recalculated." : "Profile saved.");
        go("profile");
    } catch (error) {
        showToast(error.message);
    }
}
function settings() { return shell("PREFERENCES", "Settings", "Customize your GoalMate experience") + `<div class="card">${[["Smart recommendations", "Continuously update recommendations using progress.", true], ["Learning reminders", "Remind me about today's learning plan.", true], ["Career alerts", "Notify me about relevant opportunities.", false], ["Weekly progress report", "Receive a weekly learning summary.", true]].map(x => `<div class="setting"><div><b>${x[0]}</b><p>${x[1]}</p></div><button class="switch ${x[2] ? "on" : ""}" onclick="this.classList.toggle('on')"><i></i></button></div>`).join("")}</div>` }

let learningCardsCache = [];
let learningResourceById = new Map();
let learningSearch = "";
let learningTypeFilter = "all";
let learningDifficultyFilter = "all";
let learningSort = "recommended";
let plannerSkillCache = [];
let pendingLearning = null;

function todayIso(offset = 0) {
    const date = new Date();
    date.setDate(date.getDate() + offset);
    return date.toISOString().slice(0, 10);
}

function resourceCard(resource, index, activityType) {
    const type = activityType || resource.content_type || resource.type || "resource";
    const status = resource.status || "not_started";
    const statusLabel = status === "completed" ? "Completed" : status === "in_progress" ? "In Progress" : "Not Started";
    const url = /^https?:\/\//i.test(String(resource.url || "")) ? resource.url : "";
    const hours = Number(resource.estimated_hours || 0);
    const duration = resource.duration || (hours ? `${hours}h` : "");
    const thumbnail = resource.thumbnail && /^https?:\/\//i.test(resource.thumbnail) ? `<img src="${esc(resource.thumbnail)}" alt="">` : `<div class="resource-icon">${type === "video" ? "▶" : type === "documentation" ? "▤" : "◇"}</div>`;
    const notes = resource.learning_log?.notes || "";
    return `<article class="card resource-card learning-resource-card" data-resource-id="${esc(resource.resource_id)}" data-resource-title="${esc(String(resource.title || "").toLowerCase())}" data-resource-skill="${esc(String(resource.skill_name || "").toLowerCase())}" data-resource-type="${esc(type)}" data-resource-difficulty="${esc(String(resource.difficulty || ""))}" data-resource-platform="${esc(String(resource.platform || "").toLowerCase())}" data-resource-reason="${esc(String(resource.recommendation_reason || "").toLowerCase())}" data-resource-priority="${Number(resource.recommendation_priority || 999)}" data-resource-hours="${Number(resource.estimated_hours || 0)}" data-resource-status="${status}">
        <div class="resource-cover">${thumbnail}<span>${esc(type)}</span></div>
        <div class="learning-card-heading"><h3>${esc(resource.title || "Learning resource")}</h3><span class="learning-status ${status}">${statusLabel}</span></div>
        <p>${esc(resource.platform || resource.channel || "Learning resource")}</p>
        <div class="learning-resource-meta"><span>Skill: <b>${esc(resource.skill_name || "Career skill")}</b></span>${resource.category ? `<span>Category: <b>${esc(resource.category)}</b></span>` : ""}${type === "video" && resource.video_match_scope ? `<span>Tutorial scope: <b>${resource.video_match_scope === "skill" ? "Skill specific" : "Broader topic"}</b></span>` : ""}${duration ? `<span>Duration: <b>${esc(duration)}</b></span>` : ""}</div>
        <p class="learning-reason">${esc(resource.recommendation_reason || "Relevant to your career skill plan")}</p>
        ${notes ? `<div class="learning-notes-preview">Note: ${esc(notes)}</div>` : ""}
        <div class="resource-actions">
            ${url ? `<a class="btn secondary" href="${esc(type === "video" ? (resource.video_url || url) : (resource.documentation_url || url))}" target="_blank" rel="noopener noreferrer">${type === "video" ? "Watch Video" : "Open Documentation ↗"}</a>` : `<button class="btn secondary" disabled title="No valid resource URL is available">Resource unavailable</button>`}
            <button class="btn primary" onclick="openLearningProgress('${esc(String(resource.resource_id).replace(/'/g, "\\'"))}')">${status === "completed" ? "Update Progress" : "Track Progress"}</button>
        </div>
    </article>`;
}

async function learnhub() {
    let hub;
    try {
        const query = focusedLearningSkill ? `?skill=${encodeURIComponent(focusedLearningSkill)}` : "";
        hub = await apiMe("/api/me/learning-hub" + query);
    } catch (error) {
        return shell("LEARNING HUB", "Learning Hub", "Personalized resources and learning progress", "<button class='btn secondary' onclick='refreshLearningHub()'>↻ Refresh</button>") + `<div class="card empty-state" role="alert">${esc(error.message || "Learning resources could not be loaded.")} Please refresh to try again.</div>`;
    }
    const profile = await loadProfile();
    const skillNamesById = new Map([...(profile?.skills || []), ...(profile?.gap?.required_skills || [])].map(skill => [String(skill.skill_id || "").toLowerCase(), skill.skill_name]));
    const seenResources = new Set();
    learningCardsCache = (hub.resources || []).map(resource => {
        const skillId = String(resource.skill_id || "");
        const url = resource.url || resource.documentation_url || resource.video_url || resource.video_search_url || "";
        const type = resource.content_type || resource.resource_type || resource.type || (/youtube\.com|youtu\.be/i.test(url) ? "video" : "resource");
        return {
            ...resource,
            resource_id: resource.resource_id || resource.id || `${skillId}-${resource.title || "resource"}`,
            skill_name: resource.skill_name || resource.skill || resource.matched_skills || skillNamesById.get(skillId.toLowerCase()) || "Career skill",
            content_type: type.toLowerCase().includes("video") || /youtube\.com|youtu\.be/i.test(url) ? "video" : type.toLowerCase().includes("doc") ? "documentation" : type.toLowerCase().includes("course") ? "course" : type,
            difficulty: resource.difficulty || resource.level || "Not specified",
            url,
            estimated_hours: resource.estimated_hours || resource.duration_hours || "",
            platform: resource.platform || resource.channel || "",
            recommendation_reason: resource.recommendation_reason || "Relevant to your target role and skill gaps",
            status: resource.status || "not_started",
        };
    }).filter(resource => {
        const key = String(resource.resource_id || `${resource.url}|${resource.title}`).toLowerCase();
        if (seenResources.has(key)) return false;
        seenResources.add(key);
        return true;
    });
    learningResourceById = new Map(learningCardsCache.map(resource => [String(resource.resource_id), resource]));
    const difficultyValues = [...new Set(learningCardsCache.map(resource => resource.difficulty).filter(value => value && value !== "Not specified"))].sort();
    let visibleResources = learningCardsCache.filter(resource => {
        const type = resource.content_type || "resource";
        const typeMatches = learningTypeFilter === "all" || (learningTypeFilter === "other" ? !["video", "documentation", "course"].includes(type) : learningTypeFilter === "courses" ? type === "course" : type === learningTypeFilter);
        const difficultyMatches = learningDifficultyFilter === "all" || resource.difficulty === learningDifficultyFilter;
        const query = learningSearch.toLowerCase().trim();
        const searchMatches = !query || [resource.title, resource.skill_name, resource.content_type, resource.platform, resource.recommendation_reason].some(value => String(value || "").toLowerCase().includes(query));
        return typeMatches && difficultyMatches && searchMatches;
    });
    visibleResources.sort((a, b) => learningSort === "title" ? a.title.localeCompare(b.title) : learningSort === "duration" ? Number(a.estimated_hours || 0) - Number(b.estimated_hours || 0) : learningSort === "status" ? String(a.status).localeCompare(String(b.status)) : Number(a.recommendation_priority || 999) - Number(b.recommendation_priority || 999) || a.title.localeCompare(b.title));
    const summary = hub.summary || { total_resources: learningCardsCache.length, in_progress: 0, completed: 0, learning_minutes: 0 };
    const learningTime = summary.learning_minutes >= 60 ? `${Math.floor(summary.learning_minutes / 60)}h ${summary.learning_minutes % 60}m` : `${summary.learning_minutes || 0}m`;
    const summaryCard = (label, value, hint) => `<div class="card stat learning-stat"><div class="stat-top"><span>${label}</span><div class="stat-icon">◇</div></div><div class="stat-value">${value}</div><div class="green" style="font-size:8px;margin-top:4px">${hint}</div></div>`;
    const focusCard = focusedLearningSkill ? `<div class="card today-focus focused-learning">${head("Roadmap focus", focusedRoadmapTitle || focusedLearningSkill)}<p>Resources here support this roadmap skill. Record learning progress, then update the roadmap or skill status when you have evidence.</p><div class="chips"><span class="chip">${esc(focusedLearningSkill)}</span>${focusedRoadmapItemId ? `<span class="chip">Roadmap item #${focusedRoadmapItemId}</span>` : ""}</div><button class="btn secondary" onclick="clearLearningFocus()">Clear focus</button></div>` : "";
    const recommended = learningCardsCache.filter(resource => Number(resource.recommendation_priority || 999) <= 4).slice(0, 4);
    const recommendedCard = `<div class="card learning-next-card"><div class="card-head"><div><div class="card-title">Recommended Next</div><div class="card-sub">Prioritized from your role gaps and roadmap</div></div></div>${recommended.map(resource => `<div class="learning-next-row"><div><b>${esc(resource.title)}</b><small>${esc(resource.skill_name)} · ${esc(resource.recommendation_reason)}</small></div><button class="btn secondary" onclick="focusLearningResource('${esc(String(resource.resource_id).replace(/'/g, "\\'"))}')">View</button></div>`).join("") || `<div class="learning-next-empty">No top-priority resource matches right now. Browse the resources below or update your target skills.</div><button class="btn secondary" onclick="go('skills')">Review My Skills</button>`}</div>`;
    const recentLearning = (hub.recent_learning || []).map(log => `<div class="learning-history-row"><div><b>${esc(log.title || log.skill_name)}</b><small>${esc(log.skill_name)} · ${esc(log.completed_at ? log.completed_at.slice(0, 10) : "Learning session")}</small>${log.notes ? `<p>${esc(log.notes)}</p>` : ""}</div><span class="chip">${log.duration_minutes || 0} min</span></div>`).join("");
    return shell("LEARNING HUB", "Learning Hub", focusedLearningSkill ? `Resources for ${focusedLearningSkill}` : "Your next resources based on your target role, learning progress, and roadmap", "<button class='btn secondary' onclick='refreshLearningHub()'>↻ Refresh</button><button class='btn primary' onclick='go(\"roadmap\")'>View Roadmap</button>") + `
        <div class="grid stats learning-summary">${summaryCard("Total Resources", summary.total_resources || 0, "In your personalized Hub")}${summaryCard("In Progress", summary.in_progress || 0, "Resume where you left off")}${summaryCard("Completed", summary.completed || 0, "Distinct resources completed")}${summaryCard("Learning Time", learningTime, "Recorded learning sessions")}</div>
        ${focusedLearningSkill ? `<div class="grid two learning-overview-row">${focusCard}${recommendedCard}</div>` : `<div class="learning-overview-row learning-overview-single">${recommendedCard}</div>`}
<div class="card learning-catalog"><div class="card-head"><div><div class="card-title">Learning Resources</div><div class="card-sub">Videos, documentation, courses, and other role-related resources</div></div><span id="learningResourceCount" class="chip">${visibleResources.length} shown</span></div><div class="learning-filters"><input type="search" value="${esc(learningSearch)}" placeholder="Search title, skill, or platform" oninput="setLearningSearch(this.value)"><select onchange="setLearningType(this.value)"><option value="all" ${learningTypeFilter === "all" ? "selected" : ""}>All resource types</option><option value="video" ${learningTypeFilter === "video" ? "selected" : ""}>Videos</option><option value="documentation" ${learningTypeFilter === "documentation" ? "selected" : ""}>Documentation</option><option value="courses" ${learningTypeFilter === "courses" ? "selected" : ""}>Courses</option><option value="other" ${learningTypeFilter === "other" ? "selected" : ""}>Other</option></select><select onchange="setLearningDifficulty(this.value)"><option value="all">All difficulties</option>${difficultyValues.map(value => `<option value="${esc(value)}" ${learningDifficultyFilter === value ? "selected" : ""}>${esc(value)}</option>`).join("")}</select><select onchange="setLearningSort(this.value)"><option value="recommended" ${learningSort === "recommended" ? "selected" : ""}>Sort: recommended</option><option value="title" ${learningSort === "title" ? "selected" : ""}>Sort: title</option><option value="duration" ${learningSort === "duration" ? "selected" : ""}>Sort: duration</option><option value="status" ${learningSort === "status" ? "selected" : ""}>Sort: status</option></select></div></div>
        <div class="learning-resource-grid">${learningCardsCache.map(resource => resourceCard(resource, 0, resource.content_type)).join("")}<div class="card empty-state learning-filter-empty" ${learningCardsCache.length ? "hidden" : ""}>${learningCardsCache.length ? "No resources match these filters. Adjust your search or filters." : "No resources are currently mapped to your role or skills. Update your target role or revisit My Skills to refresh recommendations."}</div></div>
        <div class="card learning-history">${head("Recent Learning", "Your saved learning sessions and completion history")}${recentLearning || `<div class="empty-state">Learning sessions you track will appear here.</div>`}</div>`;
}

function focusLearningResource(resourceId) {
    const resource = learningResourceById.get(String(resourceId));
    if (!resource) return;
    focusedLearningSkill = resource.skill_name;
    focusedRoadmapTitle = resource.skill_name;
    go("learning");
}

function applyLearningFilters() {
    const query = learningSearch.toLowerCase().trim();
    const cards = [...document.querySelectorAll(".learning-resource-card")];
    let visible = 0;
    const matches = card => {
        const type = card.dataset.resourceType;
        const typeMatches = learningTypeFilter === "all" || (learningTypeFilter === "other" ? !["video", "documentation", "course"].includes(type) : learningTypeFilter === "courses" ? type === "course" : type === learningTypeFilter);
        const searchMatches = !query || ["title", "skill", "type", "platform", "reason"].some(field => (card.dataset[`resource${field[0].toUpperCase()}${field.slice(1)}`] || "").toLowerCase().includes(query));
        return typeMatches && (learningDifficultyFilter === "all" || card.dataset.resourceDifficulty === learningDifficultyFilter) && searchMatches;
    };
    cards.forEach(card => { const show = matches(card); card.hidden = !show; if (show) visible++; });
    const grid = document.querySelector(".learning-resource-grid");
    if (learningSort !== "recommended" && grid) cards.sort((a, b) => learningSort === "title" ? a.dataset.resourceTitle.localeCompare(b.dataset.resourceTitle) : learningSort === "duration" ? Number(a.dataset.resourceHours) - Number(b.dataset.resourceHours) : a.dataset.resourceStatus.localeCompare(b.dataset.resourceStatus)).forEach(card => grid.insertBefore(card, grid.querySelector(".learning-filter-empty")));
    const count = document.getElementById("learningResourceCount"); if (count) count.textContent = `${visible} shown`;
    const empty = grid?.querySelector(".learning-filter-empty"); if (empty) { empty.hidden = visible > 0; empty.textContent = cards.length ? "No resources match these filters. Adjust your search or filters." : "No resources are currently mapped to your role or skills. Update your target role or revisit My Skills to refresh recommendations."; }
}
function setLearningSearch(value) { learningSearch = value; applyLearningFilters(); }
function setLearningType(value) { learningTypeFilter = value; applyLearningFilters(); }
function setLearningDifficulty(value) { learningDifficultyFilter = value; applyLearningFilters(); }
function setLearningSort(value) { learningSort = value; applyLearningFilters(); }
async function refreshLearningHub() { return go("learning"); }

function openLearningProgress(resourceId) {
    const resource = learningResourceById.get(String(resourceId));
    if (!resource) { showToast("This resource is no longer available. Refresh the Hub."); return; }
    const log = resource.learning_log || {};
    const done = log.status === "completed";
    showModal(`<button class="close" onclick="closeModal()">×</button><div class="eyebrow">LEARNING TRACKER</div><h2>${esc(resource.title)}</h2><p>Track time spent and notes for <b>${esc(resource.skill_name)}</b>. Opening a resource never changes its completion status.</p><div class="field"><label>Status</label><select id="resourceProgressStatus"><option value="not_started" ${(log.status || "not_started") === "not_started" ? "selected" : ""}>Not Started</option><option value="in_progress" ${log.status === "in_progress" ? "selected" : ""}>In Progress</option><option value="completed" ${done ? "selected" : ""}>Completed</option></select></div><div class="field"><label>Additional learning time (minutes)</label><input id="resourceProgressMinutes" type="number" min="0" max="1440" value="0" placeholder="0"></div><div class="field"><label>Notes (optional)</label><textarea id="resourceProgressNotes" rows="3" maxlength="4000" placeholder="What did you learn or want to revisit?">${esc(log.notes || "")}</textarea></div><p class="learning-log-total">Previously recorded: ${Number(log.duration_minutes || 0)} minutes${log.completed_at ? ` · completed ${esc(log.completed_at.slice(0, 10))}` : ""}</p><div class="resource-actions"><button class="btn secondary" onclick="saveLearningResource('${esc(String(resourceId).replace(/'/g, "\\'"))}')">Save Progress</button><button class="btn primary" onclick="saveLearningResource('${esc(String(resourceId).replace(/'/g, "\\'"))}', 'completed')">${done ? "Save Completion" : "Mark Completed"}</button></div>`);
}

async function saveLearningResource(resourceId, forcedStatus = null) {
    const resource = learningResourceById.get(String(resourceId));
    if (!resource) { showToast("Resource is no longer available. Refresh and try again."); return; }
    const status = forcedStatus || document.getElementById("resourceProgressStatus")?.value || "not_started";
    const minutesInput = document.getElementById("resourceProgressMinutes");
    const minutes = Number(minutesInput?.value ?? 0);
    const notes = document.getElementById("resourceProgressNotes")?.value || "";
    if (!Number.isInteger(minutes) || minutes < 0 || minutes > 1440) { minutesInput?.focus(); showToast("Enter learning time from 0 to 1440 minutes."); return; }
    if (status === "completed" && minutes < 1 && resource.status !== "completed") { minutesInput?.focus(); showToast("Record at least one minute before completing this resource."); return; }
    if (!isAuthenticated()) { showToast("Please log in to save learning progress."); return; }
    try {
        await apiMe(`/api/me/learning-hub/resources/${encodeURIComponent(resourceId)}`, { method: "PATCH", body: JSON.stringify({ resource_id: resource.resource_id, skill_name: resource.skill_name, title: resource.title, activity_type: resource.content_type, resource_url: resource.url, duration_minutes: minutes, notes, status }) });
        closeModal();
        showToast("Learning progress saved. Update skill proficiency separately when ready.");
        await go("learning");
    } catch (error) { showToast(error.message || "Could not save learning progress."); }
}

function startLearning(skill, activityType, title, url, dayPlanId, projectId, taskId = null, planItemId = null, roadmapItemId = null) {
    pendingLearning = { skill, activityType, title, url, dayPlanId, projectId, taskId, planItemId, roadmapItemId };
    showModal(`<button class="close" onclick="closeModal()">×</button><div class="eyebrow">LEARNING SESSION</div><h2>${esc(title)}</h2><p>Record time spent on this learning task. Skill proficiency is updated separately in My Skills.</p><div class="field"><label>Minutes spent</label><input id="learningMinutes" type="number" min="1" max="1440" value="45"></div><div class="field"><label>Notes (optional)</label><textarea id="learningNotes" rows="3" maxlength="4000" placeholder="What did you learn?"></textarea></div><button class="login-btn" onclick="completeLearning()">Save learning session</button>`);
}

async function completeLearning() {
    if (!pendingLearning) return;
    if (!isAuthenticated()) { showToast("Please login again to save completion."); return; }
    const minutes = Number(document.getElementById("learningMinutes")?.value || 0);
    const notes = document.getElementById("learningNotes")?.value || "";
    if (!Number.isInteger(minutes) || minutes < 1 || minutes > 1440) { document.getElementById("learningMinutes")?.focus(); showToast("Enter learning time from 1 to 1440 minutes."); return; }
    if (notes.length > 4000) { showToast("Notes must be 4000 characters or fewer."); return; }
    try {
        await apiMe("/api/me/learning-logs", {
            method: "POST",
            body: JSON.stringify({
                skill_name: pendingLearning.skill,
                activity_type: pendingLearning.activityType,
                title: pendingLearning.title,
                duration_minutes: minutes,
                notes,
                resource_url: pendingLearning.url,
                roadmap_item_id: pendingLearning.roadmapItemId,
                project_id: pendingLearning.projectId,
                day_plan_id: pendingLearning.dayPlanId
            })
        });
        if (pendingLearning.dayPlanId) {
            await apiMe(`/api/me/day-plans/${pendingLearning.dayPlanId}`, {
                method: "PATCH",
                body: JSON.stringify({ status: "completed" })
            });
        }
        if (pendingLearning.planItemId) {
            await apiMe(`/api/me/daily-plan/items/${pendingLearning.planItemId}`, {
                method: "PATCH",
                body: JSON.stringify({ status: "completed" })
            });
        }
        if (pendingLearning.taskId) {
            await apiMe(`/api/me/project-tasks/${pendingLearning.taskId}`, {
                method: "PATCH",
                body: JSON.stringify({ status: "completed" })
            });
        }
        closeModal();
        profileCache = null;
        pendingLearning = null;
        profileCache = null;
        showToast("Learning session saved. Review My Skills or your roadmap when ready.");
        go("learning");
    } catch (error) {
        showToast(error.message);
    }
}

function clearLearningFocus() {
    focusedLearningSkill = "";
    focusedRoadmapItemId = null;
    focusedRoadmapTitle = "";
    go("learning");
}

async function dayplanner() {
    let projects = [];
    let today = { has_plan: false };
    const profile = await loadProfile();
    plannerSkillCache = [...missingRows(profile).map(s => s.skill_name), ...skillRows(profile).map(s => s.skill_name)].filter(Boolean);
    try {
        const data = await apiMe("/api/me/user-projects");
        projects = data.projects || [];
        today = await apiMe("/api/me/today-skill");
    } catch (error) {
        return shell("PROJECT PLAN", "Project Tasks", "Login is required to save project start dates and daily skills") + `<div class="card empty-state">Please login again so your project plan can sync with the backend.</div>`;
    }
    const projectCards = projects.map(project => `<div class="card project-plan-card">
        ${head(project.title, `${project.target_skill || "Skill project"} · starts ${project.start_date}`)}
        <p>${project.description || "Daily skills are attached to this project."}</p>
        ${bar(project.progress || 0)}
        <div class="planner-days">${(project.days || []).map(day => `<div class="planner-day ${day.status}">
            <div><b>Day ${day.day_number}: ${day.skill_name}</b><small>${day.plan_date || "No date"} · ${day.topic || "Skill practice"} · ${day.status}</small></div>
            ${day.status === "completed" ? `<span class="chip">Complete</span>` : `<button class="btn secondary" onclick="completeDayPlan(${day.id}, '${day.skill_name}', '${day.topic || day.skill_name}', ${project.id})">Complete</button>`}
        </div>`).join("") || `<div class="empty-state">No days planned yet.</div>`}</div>
        <div class="resource-actions"><button class="btn secondary" onclick="openDayPlanModal(${project.id})">Add day skill</button><button class="btn primary" onclick="openProjectRoadmap(${project.id})">Project workspace</button></div>
    </div>`).join("");
    const todayHtml = today.has_plan ? `<div class="card today-focus">${head("Today learn", today.day.skill_name)}<p>${today.day.topic || today.day.description || "Focused learning for today."}</p><div class="chips"><span class="chip">${today.project.title}</span><span class="chip">Day ${today.day.day_number}</span></div><button class="btn primary" onclick="completeDayPlan(${today.day.id}, '${today.day.skill_name}', '${today.day.topic || today.day.skill_name}', ${today.project.id})">Finish today's task</button></div>` : `<div class="card today-focus">${head("Today learn", "No skill selected")}<p>Add a day skill to an active project. If you set today's date, it will appear here.</p></div>`;
    return shell("PROJECT PLAN", "Project Tasks", "Set project start day, choose which skill to learn today, and track completion", "") + `<div class="grid two">${todayHtml}<div class="card">${head("Suggested skills", "Pick one for today's plan")}<div class="chips">${plannerSkillCache.slice(0, 12).map(skill => `<span class="chip">${skill}</span>`).join("") || `<span class="chip">Add skills first</span>`}</div></div></div><div class="learning-section"><div class="project-plan-grid">${projectCards || `<div class="card empty-state">No project plans yet. Choose Manage &amp; Plan from a recommended project.</div>`}</div></div>`;
}

function openDayPlanModal(projectId) {
    const skillOptions = plannerSkillCache.map(skill => `<option>${skill}</option>`).join("");
    showModal(`<button class="close" onclick="closeModal()">×</button><div class="eyebrow">PROJECT TASK</div><h2>Create project task</h2><div class="field"><label>Task title</label><input id="dayTopic" placeholder="e.g. Train the model"></div><div class="field"><label>Skill practiced</label><select id="daySkill"><option value="">Choose skill</option>${skillOptions}</select></div><div class="select-grid"><div class="field"><label>Priority</label><select id="taskPriority"><option>medium</option><option>high</option><option>low</option></select></div><div class="field"><label>Due date</label><input id="dayDate" type="date" value="${todayIso()}"></div></div><div class="field"><label>Estimated minutes</label><input id="dayMinutes" type="number" min="5" value="60"></div><button class="login-btn" onclick="createDayPlan(${projectId})">Save task</button>`);
}

async function createDayPlan(projectId) {
    try {
        const skill = document.getElementById("daySkill").value || "Skill practice";
        await apiMe("/api/me/project-tasks", {
            method: "POST",
            body: JSON.stringify({
                project_id: projectId,
                title: document.getElementById("dayTopic").value || skill,
                status: "todo",
                priority: document.getElementById("taskPriority").value || "medium",
                due_date: document.getElementById("dayDate").value || todayIso(),
                estimated_minutes: Number(document.getElementById("dayMinutes").value || 60),
                skills: [{ skill_name: skill, learning_type: "Apply", learning_outcome: `Practice ${skill} in a project task.` }]
            })
        });
        closeModal();
        showToast("Project task saved.");
        go("projects");
    } catch (error) {
        showToast(error.message);
    }
}

function completeDayPlan(dayId, skill, topic, projectId) {
    startLearning(skill, "project", topic || skill, "", dayId, projectId);
}

function completeProjectTask(taskId, skill, title, projectId) {
    startLearning(skill, "project", title || skill, "", null, projectId, taskId);
}

async function addTaskToToday(taskId) {
    try {
        await apiMe(`/api/me/project-tasks/${taskId}/today`, {
            method: "POST",
            body: JSON.stringify({ plan_date: todayIso() })
        });
        showToast("Task added to today's plan.");
        go("projects");
    } catch (error) {
        showToast(error.message);
    }
}

async function markProjectComplete(projectId) {
    return openProjectRoadmap(projectId);
}

async function downloadProgressReport() {
    try {
        if (!isAuthenticated()) {
            showToast("Please login to download your progress report.");
            return;
        }
        showToast("Generating PDF report...");
        const response = await fetch(API_BASE_URL + "/api/me/progress-report", {
            credentials: "same-origin",
            headers: authHeaders()
        });
        if (!response.ok) {
            const err = await response.json().catch(() => ({}));
            throw new Error(err.detail || "Could not generate progress report");
        }
        const blob = await response.blob();
        const url = window.URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = `GoalMate_Progress_Report.pdf`;
        document.body.appendChild(a);
        a.click();
        a.remove();
        window.URL.revokeObjectURL(url);
        showToast("Progress report downloaded.");
    } catch (error) {
        showToast(error.message);
    }
}

async function achievements() {
    let statsData;
    try {
        statsData = await apiMe("/api/me/learning-stats");
    } catch (error) {
        return shell("ANALYTICS", "Your Progress", "Complete videos, docs and project tasks to unlock progress") + `<div class="card empty-state">Login is required to show synced progress.</div>`;
    }
    const daily = Object.entries(statsData.daily_minutes || {}).reverse();
    return shell("ANALYTICS", "Your Progress", "Progress after every completed task, video, documentation or project", "<button class='btn primary' onclick='downloadProgressReport()'>⬇ Download Report (PDF)</button><button class='btn secondary' onclick='go(\"learning\")'>Learn more</button>") + `
        <div class="grid stats">${stats("◷", "Learning Hours", statsData.total_hours + "h", "Total logged")}${stats("✓", "Sessions", statsData.total_sessions, "Tasks complete")}${stats("▶", "Videos", statsData.videos_watched, "Watched")}${stats("▤", "Docs Read", statsData.docs_read, "Documentation")}</div>
        <div class="grid two" style="margin-top:15px"><div class="card">${head("Last 7 days", "Minutes completed")}<div class="chart">${daily.map(([day, minutes]) => `<div class="col"><i style="height:${Math.min(100, Math.max(8, minutes))}%"></i><span>${day.slice(5)}</span></div>`).join("")}</div></div><div class="card">${head("Skill breakdown", "Where time went")}${Object.entries(statsData.skill_stats || {}).slice(0, 6).map(([skill, item]) => `<div style="margin:13px 0"><div style="display:flex;justify-content:space-between;font-size:9px;margin-bottom:5px"><b>${skill}</b><span>${item.minutes} min</span></div>${bar(Math.min(100, item.minutes))}</div>`).join("") || `<div class="empty-state">No completed learning yet.</div>`}</div></div>
        <div class="learning-section">${head("Progress milestones", "Badges appear after completion")}<div class="achievement-grid">${(statsData.achievements || []).map(item => `<div class="card achievement-card"><div class="achievement-icon">${item.icon}</div><h3>${item.title}</h3><p>${item.description}</p></div>`).join("") || `<div class="card empty-state">Complete your first task to unlock the first badge.</div>`}</div></div>`;
}

const pages = { dashboard, roadmap, skills: skillsPage, projects: projectsPage, learning, progress, career, cv, notifications, profile, settings };
const renderedPageCache = new Map();
let activeNavigation = 0;
const pageLoadingCopy = {
    dashboard: ["YOUR CAREER JOURNEY", "Dashboard", "Loading your latest progress…"],
    roadmap: ["YOUR CAREER JOURNEY", "Career Roadmap", "Loading your saved milestones…"],
    skills: ["SKILL INTELLIGENCE", "My Skills", "Loading your career skill profile…"],
    projects: ["PROJECT LAB", "Projects", "Loading recommendations and saved projects…"],
    learning: ["LEARNING HUB", "Learning Hub", "Loading personalized learning resources…"]
};
async function refreshProjects() {
    profileCache = null;
    return go("projects");
}

async function go(name) {
    if (!pages[name]) return;
    const navigation = ++activeNavigation;
    const cached = renderedPageCache.get(name);
    const loading = pageLoadingCopy[name] || ["WORKSPACE", name[0].toUpperCase() + name.slice(1), "Getting your workspace ready…"];
    page.innerHTML = cached || `${shell(...loading)}<div class="page-loading" role="status" aria-live="polite"><span class="page-loading-spinner"></span><span>Getting things ready…</span></div>`;
    document.querySelectorAll(".nav").forEach(n => n.classList.toggle("active", n.dataset.page === name));
    document.getElementById("crumb").innerHTML = `Workspace / <b>${name.replace(/\b\w/g, x => x.toUpperCase())}</b>`;
    document.getElementById("sidebar").classList.remove("open");
    window.scrollTo({ top: 0, behavior: "smooth" });
    try {
        const html = await pages[name]();
        renderedPageCache.set(name, html);
        if (navigation !== activeNavigation) return;
        page.innerHTML = html;
        if (name === "projects") applyProjectsFilters();
    } catch (error) {
        if (navigation !== activeNavigation) return;
        if (!cached) page.innerHTML = shell("CONNECTION REQUIRED", "Workspace unavailable", "GoalMate could not load your saved data") + `<div class="card empty-state">${esc(error.message || "Please sign in again and try once more.")}</div>`;
        showToast(error.message || "Could not load your saved workspace.");
    }
}
document.querySelectorAll(".nav[data-page]").forEach(n => {
    n.addEventListener("click", () => go(n.dataset.page));
});
const logoutBtn = document.getElementById("logoutBtn");
if (logoutBtn) logoutBtn.addEventListener("click", logoutUser);
function toggleSide() { document.getElementById("sidebar").classList.toggle("open") }
function showToast(t) { toast.textContent = t; toast.classList.add("show"); setTimeout(() => toast.classList.remove("show"), 2200) }
function showModal(h) {
    box.classList.toggle("project-roadmap-dialog", h.includes("project-roadmap-modal"));
    box.innerHTML = h;
    modal.classList.add("show");
}
function closeModal() { modal.classList.remove("show") }
modal.onclick = e => { if (e.target === modal) closeModal() }
function skillModal() { showModal(`<button class="close" onclick="closeModal()">×</button><div class="eyebrow">NEXT SKILL</div><h2>Statistics for Machine Learning</h2><p>Statistics is your highest-priority next skill based on your current roadmap and ${state.target} goal.</p><div class="card" style="background:#fafaff;box-shadow:none"><b style="font-size:9px">Learning plan</b><p>Probability → distributions → descriptive statistics → hypothesis testing → model evaluation.</p></div><button class="btn primary" onclick="closeModal();showToast('Statistics added to today’s plan')">Add to today's plan</button>`) }
function openSearch() { showModal(`<button class="close" onclick="closeModal()">×</button><div class="eyebrow">GLOBAL SEARCH</div><h2>Search GoalMate</h2><p>Search skills, projects, roadmap stages or career paths.</p><input autofocus placeholder="Try: Machine Learning" style="width:100%;height:43px;border:1px solid var(--line);border-radius:10px;padding:0 11px;font-size:10px">`) }

document.addEventListener("keydown", e => { if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); openSearch() } });
// Dummy event listener removed for dynamic CV integration

// Start after the page registry and navigation handlers are ready.
(async () => {
    const restored = await checkSavedUser();
    if (!restored) showAuth("login");
    else updateNotificationBadges();
})();

// Background notification polling pauses while the tab is hidden.
setInterval(() => {
    if (isAuthenticated() && !document.hidden) {
        updateNotificationBadges();
    }
}, 30000);
document.addEventListener("visibilitychange", () => {
    if (!document.hidden && isAuthenticated()) updateNotificationBadges();
});
