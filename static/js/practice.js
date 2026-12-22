(() => {
  const lessons = {
    'dashboard.index': ['Dashboard', '.page-title', 'Check today’s progress',
      'Tick Reading to see how your daily count changes.',
      '<label><input type="checkbox"> Reading</label><label><input type="checkbox" checked disabled> Morning walk</label>',
      el => el.checked ? '2 of 2 habits done today.' : '',
      'All open tasks stay here until you finish or delete them. Only tasks due today count toward today’s progress. Visit Weekly review to plan your next week.'],
    'habits.index': ['Habits', '.page-title', 'Schedule a habit',
      'Imagine you have a class on Monday and Wednesday. Add Wednesday to the schedule.',
      '<div class="lesson-days"><span>Mon ✓</span><button type="button">Wed</button></div><small>Design class · 7:00 AM</small>',
      () => 'Design class is scheduled for Monday and Wednesday.',
      'Select your days when you add a habit. Each day runs from 2 AM until 2 AM the next morning. Days off keep your streak. Use the pencil to edit your schedule.'],
    'tasks.index': ['Tasks', '.page-title', 'Finish a task',
      'You’ve submitted your assignment. Change its status to Done.',
      '<label>Submit assignment<select><option>To do</option><option>Started</option><option>In progress</option><option>Done</option></select></label>',
      el => el.value === 'Done' ? 'Your assignment moved to Done.' : '',
      'Finishing a task frees a slot. Use the pencil for details, a due date or a reminder. Use Edit link and files for resources. Enable reminders on each device.'],
    'analytics.index': ['Analytics', '.page-title', 'Read a day’s results',
      'Select any date on this sample chart. The highlighted bar shows the number of habits completed.',
      '<div class="lesson-days">'+[1,3,2,0,3].map((n,i)=>'<button type="button" data-count="'+n+'" aria-label="May '+(i+1)+'"><i style="height:'+(4+n*15)+'px"></i>'+(i+1)+'</button>').join('')+'</div><small>May · 3 scheduled habits per day</small>',
      el => 'May '+el.textContent+' · '+el.dataset.count+' done · '+(3-Number(el.dataset.count))+' not done.',
      'Select a calendar date to check your own counts. Your weekly review compares the last seven complete days with the previous seven.'],
    'profile.index': ['Profile', '.page-title', 'Update a bio',
      'Choose a goal for this sample profile.',
      '<label>Bio<select><option value="">Choose a goal</option><option>Read every evening</option><option>Study before class</option></select></label>',
      el => el.value ? 'Sample bio: '+el.value+'.' : '',
      'Write your own bio under Update Profile, then choose Save Changes. Use Download my data for a personal copy of your habits, tasks and progress.'],
    'bundle.offer': ['Upgrade', '.bundle-card h1', 'Find a payment method',
      'Choose a sample region to see how checkout works. No payment will start.',
      '<label>Payment region<select><option value="">Choose a region</option><option>India</option><option>Outside India</option></select></label>',
      el => !el.value ? '' : el.value==='India' ? 'UPI · Scan the QR and submit the transaction reference for review.' : 'PayPal · Check the US dollar amount before confirming payment.',
      'On the upgrade page, select your actual region and check the price. If you have a promo code, sign in and open the promo section.'],
    'bundle.upi_review': ['UPI review', '.page-header h1', 'Check a payment safely',
      'A customer supplied a reference, but no matching credit appears in the bank app. What should you do?',
      '<button type="button">Leave it pending</button>',
      () => 'Correct. A reference alone does not confirm payment.',
      'Verify the exact reference and full amount in your bank app. Only then confirm receipt and choose Approve and unlock.']
  };
  const lesson = lessons[document.body.dataset.lesson];
  if (!lesson || !window.HTMLDialogElement) return;
  const [name,anchor,title,instruction,example,answer,tip] = lesson;
  const heading = document.querySelector(anchor);
  if (!heading) return;
  const launch = document.createElement('button');
  launch.type = 'button';
  launch.className = 'lesson-start';
  launch.textContent = 'Guide';
  launch.setAttribute('aria-haspopup','dialog');
  launch.setAttribute('aria-label', 'Try a quick demo: ' + name);
  const tools = document.querySelector('.topbar-right');
  if (tools) tools.prepend(launch);
  else heading.after(launch);

  const dialog = document.createElement('dialog');
  dialog.className = 'lesson';
  dialog.setAttribute('aria-labelledby','lesson-title');
  dialog.setAttribute('aria-describedby','lesson-guide');
  document.body.append(dialog);
  launch.onclick = () => {
    dialog.innerHTML = '<header><strong>'+name+' · Practice</strong><button type="button" data-close>Skip</button></header>'+
      '<h2 id="lesson-title">'+title+'</h2><p id="lesson-guide">'+instruction+'</p>'+
      '<section>'+example+'</section><output aria-live="polite"></output>'+
      '<p data-tip hidden>'+tip+'</p><small>Sample only. Nothing is saved.</small>'+
      '<footer><button type="button" data-again hidden>Start over</button><button type="button" data-end>Show me how</button></footer>';
    const find = s => dialog.querySelector(s);
    const end = find('[data-end]');
    const again = find('[data-again]');
    function finish(text) {
      find('output').textContent = text;
      find('[data-tip]').hidden = false;
      again.hidden = false;
      end.textContent = 'Finish';
      end.onclick = () => dialog.close();
    }
    find('[data-close]').onclick = () => dialog.close();
    again.onclick = launch.onclick;
    end.onclick = () => finish('How to use '+name);
    find('section').querySelectorAll('button,input,select').forEach(el => {
      el.addEventListener(el.tagName === 'BUTTON' ? 'click' : 'change', () => {
        if (el.tagName === 'BUTTON') {
          dialog.querySelectorAll('section button').forEach(b => b.setAttribute('aria-pressed',String(b===el)));
        }
        const message = answer(el);
        if (message) finish(message);
        else find('output').textContent = instruction;
      });
    });
    if (!dialog.open) dialog.showModal();
    dialog.scrollTop = 0;
    find('section :is(input,select,button)').focus({preventScroll:true});
  };
  dialog.onclose = () => { dialog.replaceChildren(); launch.focus({preventScroll:true}); };
})();
