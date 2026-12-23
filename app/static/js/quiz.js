/* ===================================================
   GeoQuest — Enhanced Quiz JS
   Features: free 2-step clues, manual Next button,
             rich explanations + learn links,
             server-side challenge_token, unlimited lives,
             round complete vs game over, accessible DOM
   =================================================== */

const TIME_LIMIT_SEC  = (typeof window.QUIZ_TIMER_SEC === 'number') ? window.QUIZ_TIMER_SEC : 0;
const TIME_LIMIT_MS   = TIME_LIMIT_SEC * 1000;
const NO_TIMER        = (TIME_LIMIT_SEC <= 0);
const QUIZ_POST_URL   = (typeof window.QUIZ_POST_URL === 'string') ? window.QUIZ_POST_URL : '/quiz';
const UNLIMITED_LIVES = Boolean(window.UNLIMITED_LIVES);
const MAX_LIVES       = (typeof window.MAX_LIVES === 'number') ? window.MAX_LIVES : 3;

let timerInterval = null;
let currentStreak = (typeof window.INITIAL_STREAK === 'number') ? window.INITIAL_STREAK : 0;
let roundScore    = (typeof window.INITIAL_SCORE === 'number') ? window.INITIAL_SCORE : 0;
let clueStage     = 0;
let isAnswered    = false;

// DOM refs
const form           = document.getElementById('quiz-form');
const submitBtn      = document.getElementById('submit-btn');
const resultDiv      = document.getElementById('result');
const explanationDiv = document.getElementById('explanation-card');
const bonusWrap      = document.getElementById('bonus-breakdown');
const clueBox        = document.getElementById('clue-box');
const hudScore       = document.getElementById('hud-score');
const hudStreak      = document.getElementById('hud-streak');
const hudLives       = document.getElementById('hud-lives');
const timerNum       = document.getElementById('timer-num');
const timerArc       = document.getElementById('timer-arc');
const hintBtn        = document.getElementById('hint-btn');
const nextBtn        = document.getElementById('next-question-btn');
const challengeField = document.getElementById('challenge-token');

if (form) {
    updateHUD({ streak: currentStreak, round_score: roundScore, lives: window.INITIAL_LIVES });
    if (!NO_TIMER) {
        startTimer();
    } else {
        if (timerNum) timerNum.textContent = '∞';
        if (timerArc) timerArc.style.strokeDasharray = '100 100';
    }
    form.addEventListener('submit', handleSubmit);
}

if (hintBtn) {
    hintBtn.addEventListener('click', handleClue);
}

if (nextBtn) {
    nextBtn.addEventListener('click', () => window.location.reload());
}

document.addEventListener('keydown', (e) => {
    if (isAnswered && e.key === 'Enter' && nextBtn && nextBtn.style.display !== 'none') {
        e.preventDefault();
        window.location.reload();
    }
});

// Timer
function startTimer() {
    stopTimer();
    if (NO_TIMER || isAnswered) return;
    let remaining = TIME_LIMIT_SEC;
    setTimerDisplay(remaining, TIME_LIMIT_SEC);

    timerInterval = setInterval(() => {
        remaining--;
        setTimerDisplay(remaining, TIME_LIMIT_SEC);
        if (remaining <= 0) {
            stopTimer();
            onTimerExpired();
        }
    }, 1000);
}

function stopTimer() {
    if (timerInterval) {
        clearInterval(timerInterval);
        timerInterval = null;
    }
}

function setTimerDisplay(remaining, total) {
    if (!timerNum || !timerArc) return;
    timerNum.textContent = Math.max(0, remaining);
    const pct = Math.max(0, (remaining / total) * 100);
    timerArc.style.strokeDasharray = `${pct} 100`;
    timerArc.classList.remove('warn', 'danger');
    if (remaining <= 5) timerArc.classList.add('danger');
    else if (remaining <= 9) timerArc.classList.add('warn');
}

function onTimerExpired() {
    if (!form || isAnswered) return;
    const hidden = document.createElement('input');
    hidden.type = 'hidden';
    hidden.name = 'answer';
    hidden.value = '__TIME_EXPIRED__';
    form.appendChild(hidden);
    submitAnswer(new FormData(form));
}

// Submit handler
function handleSubmit(e) {
    e.preventDefault();
    if (isAnswered) return;

    const formData = new FormData(form);
    const answer = formData.get('answer');
    if (!answer) {
        flashResult('Please choose an answer first!', false);
        // Do NOT restart or start the timer on empty submit!
        return;
    }
    stopTimer();
    submitAnswer(formData);
}

function submitAnswer(formData) {
    if (submitBtn) submitBtn.disabled = true;
    if (hintBtn) hintBtn.disabled = true;

    const doFetch = window.csrfFetch || fetch;
    doFetch(QUIZ_POST_URL, { method: 'POST', body: formData })
        .then(r => r.json())
        .then(data => {
            if (data.error) {
                flashResult('⚠️ ' + data.error, false);
                if (submitBtn) submitBtn.disabled = false;
                if (hintBtn && clueStage < 2) hintBtn.disabled = false;
                return;
            }
            handleResult(data);
        })
        .catch(() => {
            flashResult('Connection error. Please try again.', false);
            if (submitBtn) submitBtn.disabled = false;
            if (hintBtn && clueStage < 2) hintBtn.disabled = false;
        });
}

function handleResult(data) {
    isAnswered = true;
    roundScore = (typeof data.round_score === 'number') ? data.round_score : roundScore;
    currentStreak = data.streak || 0;

    highlightOptions(data.correct_answer_was, data.correct);
    updateHUD(data);

    if (data.newly_unlocked && data.newly_unlocked.length > 0) {
        data.newly_unlocked.forEach(ach => showAchievementToast(ach));
    }

    if (data.game_over) {
        flashResult(`Out of lives! The answer was "${data.correct_answer_was}". Round XP: ${roundScore}.`, false);
        hideSubmit();
        showPlayAgain('Try Again 🔄');
    } else if (data.round_complete) {
        flashResult(`🎉 Round Complete! You earned ${roundScore} XP this round.`, data.correct);
        hideSubmit();
        showPlayAgain('Start Another Round 🔄');
    } else {
        flashResult(data.feedback, data.correct);
        hideSubmit();
        if (nextBtn) {
            nextBtn.style.display = 'inline-flex';
            nextBtn.focus();
        }
    }

    showBonusChips(data);
    showExplanation(data.explanation);
}

function highlightOptions(correctAnswer, wasCorrect) {
    document.querySelectorAll('.quiz-option-label').forEach(label => {
        const input = document.getElementById(label.htmlFor);
        if (!input) return;
        if (input.value === correctAnswer) {
            label.classList.add('option-correct');
        } else if (input.checked && !wasCorrect) {
            label.classList.add('option-wrong');
        }
        input.disabled = true;
    });
}

function flashResult(msg, correct) {
    if (!resultDiv) return;
    resultDiv.textContent = msg;
    resultDiv.className = correct ? 'correct' : 'incorrect';
    resultDiv.style.display = 'block';
}

function showExplanation(exp) {
    if (!explanationDiv || !exp || !exp.text) return;
    explanationDiv.innerHTML = '';

    const heading = document.createElement('strong');
    heading.textContent = '💡 Why? ';
    explanationDiv.appendChild(heading);

    const body = document.createElement('span');
    body.textContent = exp.text;
    explanationDiv.appendChild(body);

    if (exp.compare_anchor) {
        const anchor = document.createElement('div');
        anchor.className = 'explanation-meta';
        anchor.textContent = `📏 Scale tip: ${exp.compare_anchor}.`;
        explanationDiv.appendChild(anchor);
    }

    const linksWrap = document.createElement('div');
    linksWrap.className = 'explanation-links';
    if (exp.country_url && exp.country_name) {
        const a = document.createElement('a');
        a.href = exp.country_url;
        a.textContent = `Peek at ${exp.country_name} →`;
        linksWrap.appendChild(a);
    }
    if (exp.learn_slug) {
        const l = document.createElement('a');
        l.href = `/learn/${exp.learn_slug}`;
        l.textContent = 'Read the 2-min lesson →';
        linksWrap.appendChild(l);
    }
    if (linksWrap.children.length > 0) {
        explanationDiv.appendChild(linksWrap);
    }

    explanationDiv.style.display = 'block';
}

function showBonusChips(data) {
    if (!bonusWrap || !data.correct) return;
    bonusWrap.innerHTML = '';
    const chips = [];
    if (data.base_points) chips.push(['chip-base', `+${data.base_points} base`]);
    if (data.speed_bonus) chips.push(['chip-speed', `⚡ Speed +${data.speed_bonus}`]);
    if (data.streak_bonus) chips.push(['chip-streak', `🔥 Streak +${data.streak_bonus}`]);
    chips.forEach(([cls, text]) => {
        const span = document.createElement('span');
        span.className = `bonus-chip ${cls}`;
        span.textContent = text;
        bonusWrap.appendChild(span);
    });
    if (chips.length) bonusWrap.style.display = 'flex';
}

function updateHUD(data) {
    if (hudScore) {
        hudScore.textContent = String(roundScore);
    }
    if (hudStreak) {
        const s = data.streak !== undefined ? data.streak : currentStreak;
        hudStreak.textContent = s > 0 ? `🔥 ${s}` : '—';
    }
    if (hudLives) {
        if (UNLIMITED_LIVES || data.lives === null || data.lives === undefined) {
            hudLives.textContent = '∞';
        } else {
            const alive = Math.max(0, Math.min(MAX_LIVES, data.lives));
            const dead = Math.max(0, MAX_LIVES - alive);
            hudLives.textContent = '❤️'.repeat(alive) + '🖤'.repeat(dead);
        }
    }
}

// Free 2-step scaffolded Clue
function handleClue() {
    if (isAnswered || clueStage >= 2) return;
    hintBtn.disabled = true;
    const token = challengeField ? challengeField.value : '';
    const doFetch = window.csrfFetch || fetch;

    doFetch('/quiz/hint', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ challenge_token: token }),
    })
        .then(r => r.json())
        .then(data => {
            if (data.error) {
                hintBtn.textContent = '💡 No more clues';
                return;
            }
            clueStage = data.stage || (clueStage + 1);
            if (data.clue && clueBox) {
                clueBox.textContent = data.clue;
                clueBox.style.display = 'block';
            }
            if (data.eliminate && data.eliminate.length > 0) {
                data.eliminate.forEach(val => {
                    document.querySelectorAll('.quiz-option-label').forEach(label => {
                        const input = document.getElementById(label.htmlFor);
                        if (input && input.value === val) {
                            label.classList.add('eliminated');
                            input.disabled = true;
                            input.checked = false;
                        }
                    });
                });
            }
            if (data.can_eliminate) {
                hintBtn.disabled = false;
                hintBtn.textContent = '💡 Step 2: Remove 2 wrong choices (Free)';
            } else {
                hintBtn.disabled = true;
                hintBtn.textContent = '💡 Clue used';
            }
        })
        .catch(() => {
            hintBtn.disabled = false;
        });
}

function hideSubmit() {
    const c = document.getElementById('submit-btn-container');
    if (c) c.style.display = 'none';
    if (hintBtn) hintBtn.style.display = 'none';
}

function showPlayAgain(label) {
    const c = document.getElementById('play-again-container');
    if (c) {
        c.style.display = 'block';
        const link = c.querySelector('a');
        if (link && label) link.textContent = label;
    }
}

function showAchievementToast(ach) {
    const toast = document.createElement('div');
    toast.className = 'achievement-toast';
    toast.setAttribute('role', 'status');
    toast.setAttribute('aria-live', 'polite');

    const iconDiv = document.createElement('div');
    iconDiv.className = 'toast-icon';
    iconDiv.textContent = ach.icon || '🏆';

    const bodyDiv = document.createElement('div');
    bodyDiv.style.flexGrow = '1';
    bodyDiv.style.textAlign = 'left';

    const eyebrow = document.createElement('div');
    eyebrow.className = 'toast-eyebrow';
    eyebrow.textContent = '🏆 Achievement Unlocked!';

    const title = document.createElement('div');
    title.className = 'toast-title';
    title.textContent = ach.title || '';

    const bonus = document.createElement('div');
    bonus.className = 'toast-bonus';
    bonus.textContent = `+${ach.bonus || 0} XP Bonus!`;

    bodyDiv.appendChild(eyebrow);
    bodyDiv.appendChild(title);
    bodyDiv.appendChild(bonus);
    toast.appendChild(iconDiv);
    toast.appendChild(bodyDiv);

    document.body.appendChild(toast);
    setTimeout(() => toast.remove(), 4200);
}
