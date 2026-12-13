/* ===== HabitOS Task Progress JS ===== */
let draggedId = null;
const STATUSES = ['todo','started','in_progress','done'];

function allowDrop(e) {
    e.preventDefault();
    e.currentTarget.classList.add('drag-over');
}

function drag(e, id) {
    draggedId = id;
    e.dataTransfer.setData('text/plain', id);
    setTimeout(() => {
        const el = document.getElementById(`task-${id}`);
        if (el) el.classList.add('dragging');
    }, 0);
}

function drop(e, status) {
    e.preventDefault();
    document.querySelectorAll('.kanban-col').forEach(c => c.classList.remove('drag-over'));
    const id = e.dataTransfer.getData('text/plain') || draggedId;
    if (!id) return;
    const card = document.getElementById(`task-${id}`);
    if (!card) return;
    card.classList.remove('dragging');
    const previousCol = card.parentElement;
    const targetCol = document.getElementById(`col-${status}`);
    if (targetCol) {
        targetCol.appendChild(card);
        // add drop animation
        card.classList.add('drop-anim');
        setTimeout(() => card.classList.remove('drop-anim'), 400);
    }
    updateCounts();
    fetch(`/tasks/update/${id}`, {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({status})
    }).then(checkTaskResponse).then(() => HabitOS.saved()).catch(error => {
        previousCol.appendChild(card);
        updateCounts();
        HabitOS.notify(error.message);
    });
}

document.querySelectorAll('.kanban-col').forEach(col => {
    col.addEventListener('dragleave', e => {
        if (!col.contains(e.relatedTarget)) col.classList.remove('drag-over');
    });
});

function updateCounts() {
    STATUSES.forEach(s => {
        const col = document.getElementById(`col-${s}`);
        const cnt = document.getElementById(`count-${s}`);
        if (col && cnt) cnt.textContent = col.children.length;
    });
}

function showAddTask() { document.getElementById('addTaskModal').classList.add('active'); }

function addTask() {
    const title = document.getElementById('taskTitle').value.trim();
    if (!title) { alert('Please enter a task title.'); return; }
    const formData = new FormData();
    formData.append('title', title);
    formData.append('description', document.getElementById('taskDesc').value.trim());
    formData.append('priority', document.getElementById('taskPriority').value);
    formData.append('due_date', document.getElementById('taskDue').value);
    formData.append('website_url', document.getElementById('taskUrl').value.trim());
    for (const file of document.getElementById('taskFiles').files) formData.append('attachments', file);
    fetch('/tasks/add', {method:'POST', body: formData})
    .then(async response => {
        if (response.status === 402) {
            window.location.assign('/bundle');
            throw new Error('Upgrade to add more than two saved tasks.');
        }
        return checkTaskResponse(response);
    })
    .then(data => {
        if (data.status === 'ok') { closeModal('addTaskModal'); HabitOS.saved(); }
    }).catch(error => alert(error.message));
}

function deleteTask(id) {
    if (!confirm('Delete this task?')) return;
    fetch(`/tasks/delete/${id}`, {method:'POST'})
    .then(checkTaskResponse)
    .then(() => {
        const card = document.getElementById(`task-${id}`);
        if (card) { card.classList.add('removing'); setTimeout(() => { card.remove(); updateCounts(); HabitOS.saved(); }, 300); }
    }).catch(error => HabitOS.notify(error.message));
}

function showModal(id) { document.getElementById(id).classList.add('active'); }
function closeModal(id) {
    document.getElementById(id).classList.remove('active');
    ['taskTitle','taskDesc','taskDue'].forEach(f => { const el=document.getElementById(f); if(el) el.value=''; });
}
document.querySelectorAll('.modal-overlay').forEach(m =>
    m.addEventListener('click', e => { if(e.target===m) m.classList.remove('active'); }));

async function checkTaskResponse(response) {
    if (response.status === 413) throw new Error('Use at most 8 MB of files per task.');
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || 'Could not save the change.');
    return result;
}

async function updateResources(url, body, form) {
    try {
        await checkTaskResponse(await fetch(url, {method: 'POST', body}));
        if (form) delete form.dataset.dirty;
        await HabitOS.saved();
    } catch (error) {
        alert(error.message);
    }
}


document.addEventListener('submit', event => {
    const form = event.target.closest('.task-resources');
    if (!form) return;
    event.preventDefault();
    updateResources(form.action, new FormData(form), form);
});
document.addEventListener('click', event => {
    const button = event.target.closest('[data-remove-file]');
    if (button && confirm('Remove this file from the task?')) updateResources(button.dataset.removeFile);
});

document.addEventListener('input', event => {
    const form = event.target.closest('.task-resources');
    if (form) form.dataset.dirty = 'true';
});
