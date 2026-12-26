async function api(url, data) {
    const options = data === undefined ? {} : {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(data)};
    const response = await fetch(url, options);
    if (response.redirected) { window.location.assign(response.url); throw new Error("Your session expired. Sign in again."); }
    const result = await response.json();
    if (!response.ok) throw new Error(result.error === "blocked" ? "This IP address is blocked." : result.error === "invalid credentials" ? "Incorrect username or password." : result.error || "Request failed.");
    return result;
}
function words(value) { return [...new Set(value.trim().split(/\s+/).filter(Boolean))]; }
function status(form, message, error = false) { const el = form.querySelector('.status'); el.textContent = message; el.classList.toggle('error', error); }
const loginForm = document.querySelector('#login-form');
if (loginForm) loginForm.addEventListener('submit', async event => {
    event.preventDefault(); const button = loginForm.querySelector('button'); button.disabled = true; status(loginForm, 'Signing in...');
    try { await api('/api/login', {username: loginForm.elements.username.value, password: loginForm.elements.password.value}); window.location.assign('/'); }
    catch (error) { status(loginForm, error.message, true); }
    finally { button.disabled = false; }
});
const questionForm = document.querySelector('#question-form');
if (questionForm) questionForm.addEventListener('submit', async event => {
    event.preventDefault(); const button = questionForm.querySelector('button'); button.disabled = true; status(questionForm, 'Saving...'); document.querySelector('#saved-link').hidden = true;
    try { const result = await api('/api/question', {question: questionForm.elements.question.value, tags: words(questionForm.elements.tags.value)}); questionForm.reset(); status(questionForm, `Question #${result.question_id} saved.`); document.querySelector('#saved-link').hidden = false; }
    catch (error) { status(questionForm, error.message, true); }
    finally { button.disabled = false; }
});
const searchForm = document.querySelector('#search-form');
if (searchForm) {
    async function search() {
        const button = searchForm.querySelector('button');
        button.disabled = true;
        const results = document.querySelector('#results');
        results.replaceChildren();
        status(searchForm, 'Searching...');
        try {
            const params = new URLSearchParams({
                tags: words(searchForm.elements.tags.value.toLowerCase()).join(' ')
            });
            const rows = await api('/api/search_questions_all?' + params);
            for (const question of rows) {
                const row = results.insertRow();
                row.insertCell().textContent = question.id;
                const link = document.createElement('a');
                link.href = '/questions/' + question.id;
                link.textContent = question.content;
                row.insertCell().append(link);
            }
            status(searchForm, rows.length ? rows.length + ' results' : 'No questions found.');
        } catch (error) {
            status(searchForm, error.message, true);
        } finally {
            button.disabled = false;
        }
    }
    searchForm.addEventListener('submit', event => { event.preventDefault(); search(); });
    search();
}

const answerForm = document.querySelector('#answer-form');
if (answerForm) answerForm.addEventListener('submit', async event => {
    event.preventDefault();
    const button = answerForm.querySelector('button');
    button.disabled = true;
    status(answerForm, 'Saving...');
    try {
        const result = await api(answerForm.dataset.url, {answer: answerForm.elements.answer.value});
        window.location.assign('/answers/' + result.answer_id);
    } catch (error) {
        status(answerForm, error.message, true);
        button.disabled = false;
    }
});

const uploadForm = document.querySelector('#upload-form');
if (uploadForm) uploadForm.addEventListener('submit', async event => {
    event.preventDefault();
    const button = uploadForm.querySelector('button');
    button.disabled = true;
    status(uploadForm, 'Uploading...');
    try {
        const response = await fetch('/api/files', {method: 'POST', body: new FormData(uploadForm)});
        if (response.redirected) { window.location.assign(response.url); return; }
        const result = await response.json();
        if (!response.ok) throw new Error(result.error || 'Upload failed.');
        window.location.assign('/files/' + result.file_id);
    } catch (error) {
        status(uploadForm, error.message, true);
        button.disabled = false;
    }
});
const filesForm = document.querySelector('#files-form');
if (filesForm) {
    async function searchFiles() {
        const button = filesForm.querySelector('button');
        button.disabled = true;
        const results = document.querySelector('#file-results');
        results.replaceChildren();
        status(filesForm, 'Searching...');
        try {
            const params = new URLSearchParams({tags: words(filesForm.elements.tags.value.toLowerCase()).join(' ')});
            const files = await api('/api/search_files_all?' + params);
            for (const file of files) {
                const row = results.insertRow();
                row.insertCell().textContent = file.id;
                const link = document.createElement('a');
                link.href = '/files/' + file.id;
                link.textContent = file.file_name || 'Unnamed file';
                row.insertCell().append(link);
            }
            status(filesForm, files.length ? files.length + ' files' : 'No files found.');
        } catch (error) { status(filesForm, error.message, true); }
        finally { button.disabled = false; }
    }
    filesForm.addEventListener('submit', event => { event.preventDefault(); searchFiles(); });
    searchFiles();
}


const labelCreate = document.querySelector('#label-create');
if (labelCreate) labelCreate.addEventListener('submit', async event => {
    event.preventDefault();
    const button = labelCreate.querySelector('button');
    button.disabled = true;
    try {
        await api('/api/labels/' + labelCreate.dataset.kind, {
            tag_name: labelCreate.elements.tag_name.value,
            tag_content: labelCreate.elements.tag_content.value
        });
        window.location.assign('/labels/' + labelCreate.dataset.kind);
    } catch (error) { status(labelCreate, error.message, true); }
    finally { button.disabled = false; }
});
const labelSearch = document.querySelector('#label-search');
if (labelSearch) {
    async function searchLabels() {
        try {
            const rows = await api('/api/labels/' + labelSearch.dataset.kind + '?' + new URLSearchParams({name: labelSearch.elements.name.value}));
            const results = document.querySelector('#label-results');
            results.replaceChildren();
            for (const label of rows) {
                const row = results.insertRow();
                row.insertCell().textContent = label.tag_name;
                row.insertCell().textContent = label.tag_content || '';
            }
            status(labelSearch, rows.length + ' results');
        } catch (error) { status(labelSearch, error.message, true); }
    }
    labelSearch.addEventListener('submit', event => { event.preventDefault(); searchLabels(); });
    searchLabels();
}
for (const input of document.querySelectorAll('[data-suggest]')) {
    const box = document.createElement('div');
    box.className = 'suggestions';
    box.hidden = true;
    input.parentElement.append(box);
    let timer;
    let version = 0;
    input.addEventListener('input', () => {
        clearTimeout(timer);
        const requestVersion = ++version;
        box.hidden = true;
        const prefix = input.value.slice(0, input.selectionStart);
        const token = input.dataset.single ? input.value : prefix.split(/\s+/).pop();
        if (!token) return;
        timer = setTimeout(async () => {
            try {
                const labels = await api('/api/labels/' + input.dataset.suggest + '?' + new URLSearchParams({name: token}));
                if (version !== requestVersion) return;
                box.replaceChildren();
                for (const label of labels.slice(0, 8)) {
                    const option = document.createElement('button');
                    option.type = 'button';
                    option.textContent = label.tag_name;
                    option.addEventListener('click', () => {
                        if (input.dataset.single) input.value = label.tag_name;
                        else {
                            const start = prefix.length - token.length;
                            const suffix = input.value.slice(prefix.length).replace(/^\S*/, '');
                            input.value = input.value.slice(0, start) + label.tag_name + ' ' + suffix.trimStart();
                        }
                        version++;
                        box.hidden = true;
                        input.focus();
                    });
                    box.append(option);
                }
                box.hidden = labels.length === 0;
            } catch { box.hidden = true; }
        }, 180);
    });
    input.addEventListener('keydown', event => {
        if (event.key === 'Escape') { version++; box.hidden = true; }
        if (event.key === 'ArrowDown' && !box.hidden) { event.preventDefault(); box.querySelector('button')?.focus(); }
    });
    document.addEventListener('click', event => {
        if (!input.parentElement.contains(event.target)) { version++; box.hidden = true; }
    });
}
