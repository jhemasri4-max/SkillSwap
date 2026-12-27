import { useEffect, useState } from 'react'
import {
  ArrowDownLeft, ArrowRight, ArrowUpRight, Award, Bell, BookOpen, CalendarDays, Check,
  ChevronDown, CircleHelp, Compass, FolderOpen, GraduationCap, LogOut, Menu, MessageCircle,
  Plus, Search, Send, Settings2, Sparkles, Star, TrendingUp, Trophy, Users, X,
} from 'lucide-react'

const initialToken = localStorage.getItem('skillswap_token')

function formatApiError(detail) {
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) {
    const messages = detail.map((issue) => {
      const message = issue?.msg || issue?.message
      const location = Array.isArray(issue?.loc)
        ? issue.loc.filter((part) => part !== 'body').map((part) => String(part).replace(/_/g, ' ')).join(' > ')
        : ''
      const readableLocation = location.replace(/\b\w/g, (character) => character.toUpperCase())
      return [readableLocation, message].filter(Boolean).join(': ')
    }).filter(Boolean)
    if (messages.length) return messages.join('. ')
  }
  if (detail && typeof detail === 'object') {
    return detail.message || detail.msg || JSON.stringify(detail)
  }
  return 'Something went wrong. Please try again.'
}

async function api(path, options = {}) {
  const token = localStorage.getItem('skillswap_token')
  const response = await fetch(path, {
    ...options,
    headers: {
      ...(options.body ? { 'Content-Type': 'application/json' } : {}),
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...options.headers,
    },
    body: options.body ? JSON.stringify(options.body) : undefined,
  })
  if (response.status === 204) return null
  const result = await response.json().catch(() => ({}))
  if (!response.ok) throw new Error(formatApiError(result.detail))
  return result
}

const navItems = [
  { id: 'discover', label: 'Discover', icon: Compass },
  { id: 'skills', label: 'My skills', icon: BookOpen },
  { id: 'exchanges', label: 'My exchanges', icon: Send },
  { id: 'messages', label: 'Messages', icon: MessageCircle },
  { id: 'profile', label: 'Profile', icon: Settings2 },
]

function initials(name = '') {
  return name.split(/\s+/).filter(Boolean).slice(0, 2).map((part) => part[0]).join('').toUpperCase() || 'S'
}

function App() {
  const [token, setToken] = useState(initialToken)
  const [user, setUser] = useState(null)
  const [skills, setSkills] = useState([])
  const [mySkills, setMySkills] = useState({ teach: [], learn: [] })
  const [matches, setMatches] = useState([])
  const [requests, setRequests] = useState([])
  const [sessions, setSessions] = useState([])
  const [learningGoals, setLearningGoals] = useState([])
  const [learningProgress, setLearningProgress] = useState({
    summary: { assessment_count: 0, average_before_score: 0, average_after_score: 0, average_improvement_points: 0, positive_improvements: 0, goals_achieved: 0 },
    items: [],
  })
  const [conversations, setConversations] = useState([])
  const [thread, setThread] = useState([])
  const [activeConversationId, setActiveConversationId] = useState(null)
  const [notifications, setNotifications] = useState({ items: [], unread_count: 0 })
  const [reminders, setReminders] = useState([])
  const [notificationOpen, setNotificationOpen] = useState(false)
  const [active, setActive] = useState('discover')
  const [authMode, setAuthMode] = useState('login')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [modalError, setModalError] = useState('')
  const [notice, setNotice] = useState('')
  const [modal, setModal] = useState(null)
  const [mobileNav, setMobileNav] = useState(false)
  const [search, setSearch] = useState('')
  const [category, setCategory] = useState('All skills')
  const [auth, setAuth] = useState({ name: '', email: '', password: '' })
  const [skillForm, setSkillForm] = useState({ skill_id: '', proficiency_level: 'Intermediate' })
  const [goalForm, setGoalForm] = useState({ skill_id: '', current_proficiency: 'Beginner', target_proficiency: 'Intermediate', target_date: '', description: '', milestones: [] })
  const [profileForm, setProfileForm] = useState({
    name: '', bio: '', location: '', preferred_language: '',
    department: '', year_of_study: '', preferred_communication: '', profile_picture: '',
  })

  async function loadWorkspace() {
    try {
      const [profile, catalog, mine, recommended, exchangeRequests, upcoming, inbox, alerts] = await Promise.all([
        api('/api/users/profile'), api('/api/skills'), api('/api/skills/me'), api('/api/recommendations'),
        api('/api/requests'), api('/api/sessions'), api('/api/messages/conversations'), api('/api/notifications'),
      ])
      setUser(profile)
      setProfileForm({
        name: profile.name || '', bio: profile.bio || '', location: profile.location || '',
        preferred_language: profile.preferred_language || '', department: profile.department || '',
        year_of_study: profile.year_of_study || '', preferred_communication: profile.preferred_communication || '',
        profile_picture: profile.profile_picture || '',
      })
      setSkills(catalog)
      setMySkills(mine)
      setMatches(recommended)
      setRequests(exchangeRequests)
      setSessions(upcoming)
      setConversations(inbox)
      setNotifications(alerts)
    } catch (problem) {
      setError(problem.message)
      if (problem.message.toLowerCase().includes('credentials')) signOut()
    }
  }

  useEffect(() => {
    if (token) loadWorkspace()
  }, [token])

  useEffect(() => {
    if (!notice) return undefined
    const timeout = window.setTimeout(() => setNotice(''), 3600)
    return () => window.clearTimeout(timeout)
  }, [notice])

  useEffect(() => {
    const navigate = (event) => setActive(event.detail)
    window.addEventListener('navigate', navigate)
    return () => window.removeEventListener('navigate', navigate)
  }, [])

  function signOut() {
    localStorage.removeItem('skillswap_token')
    setToken(null)
    setUser(null)
    setError('')
  }

  async function submitAuth(event) {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      if (authMode === 'register') {
        await api('/api/auth/register', { method: 'POST', body: auth })
      }
      const result = await api('/api/auth/login', { method: 'POST', body: { email: auth.email, password: auth.password } })
      localStorage.setItem('skillswap_token', result.access_token)
      setToken(result.access_token)
    } catch (problem) {
      setError(problem.message)
    } finally {
      setBusy(false)
    }
  }

  async function perform(action, successMessage, after = loadWorkspace) {
    setBusy(true)
    setError('')
    try {
      await action()
      setModal(null)
      setNotice(successMessage)
      await after()
    } catch (problem) {
      if (modal?.kind === 'schedule') setModalError(problem.message)
      else setError(problem.message)
    } finally {
      setBusy(false)
    }
  }

  async function addSkill(kind, event) {
    event.preventDefault()
    await perform(
      () => api(`/api/skills/${kind}`, { method: 'POST', body: skillForm }),
      kind === 'teach' ? 'Skill added to your teaching list.' : 'Learning goal added.',
    )
    setSkillForm({ skill_id: '', proficiency_level: 'Intermediate' })
  }

  async function removeSkill(kind, linkId) {
    await perform(() => api(`/api/skills/${kind}/${linkId}`, { method: 'DELETE' }), 'Skill removed from your profile.')
  }

  async function createLearningGoal(event) {
    event.preventDefault()
    await perform(() => api('/api/learning-goals', { method: 'POST', body: goalForm }), 'Learning goal created.')
    setGoalForm({ skill_id: '', current_proficiency: 'Beginner', target_proficiency: 'Intermediate', target_date: '', description: '', milestones: [] })
  }

  async function updateLearningGoal(goalId, update) {
    await perform(() => api(`/api/learning-goals/${goalId}`, { method: 'PATCH', body: update }), 'Learning goal updated.')
  }

  async function deleteLearningGoal(goalId) {
    await perform(() => api(`/api/learning-goals/${goalId}`, { method: 'DELETE' }), 'Learning goal deleted.')
  }

  async function requestMatch(match) {
    const offered = skills.find((skill) => skill.name === match.can_learn_from_you[0])
    const requested = skills.find((skill) => skill.name === match.can_teach_you[0])
    if (!offered || !requested) {
      setError('Add a teaching skill and learning goal that overlap with this member first.')
      return
    }
    await perform(() => api('/api/requests', {
      method: 'POST',
      body: { receiver_id: match.user.id, skill_offered_id: offered.id, skill_requested_id: requested.id, message: 'I found our skill overlap and would love to trade sessions.' },
    }), `Exchange request sent to ${match.user.name.split(' ')[0]}.`)
  }

  async function saveProfile(event) {
    event.preventDefault()
    await perform(() => api('/api/users/profile', { method: 'PUT', body: profileForm }), 'Profile updated.')
  }

  async function changeRequest(requestId, status) {
    await perform(() => api(`/api/requests/${requestId}`, { method: 'PATCH', body: { status } }), `Request ${status}.`)
  }

  async function openConversation(partnerId) {
    setActiveConversationId(partnerId)
    setActive('messages')
    try {
      setThread(await api(`/api/messages/${partnerId}`))
      const alerts = await api('/api/notifications')
      setNotifications(alerts)
      setConversations(await api('/api/messages/conversations'))
    } catch (problem) {
      setError(problem.message)
    }
  }

  async function sendMessage(event) {
    event.preventDefault()
    if (!activeConversationId) return
    const form = event.currentTarget
    const data = new FormData(form)
    const content = String(data.get('content') || '').trim()
    if (!content) return
    setBusy(true)
    try {
      await api('/api/messages', { method: 'POST', body: { receiver_id: activeConversationId, content } })
      form.reset()
      setThread(await api(`/api/messages/${activeConversationId}`))
      setConversations(await api('/api/messages/conversations'))
      setNotice('Message sent.')
    } catch (problem) {
      setError(problem.message)
    } finally {
      setBusy(false)
    }
  }

  async function readNotification(notification) {
    if (!notification.is_read) {
      await api(`/api/notifications/${notification.id}/read`, { method: 'PATCH' })
      setNotifications(await api('/api/notifications'))
    }
  }

  async function scheduleSession(event) {
    event.preventDefault()
    setModalError('')
    const data = new FormData(event.currentTarget)
    const request = modal.request
    await perform(() => api('/api/sessions', { method: 'POST', body: {
      exchange_request_id: request.id,
      session_date: data.get('session_date'),
      start_time: data.get('start_time'),
      end_time: data.get('end_time'),
      meeting_link: data.get('meeting_link') || null,
      notes: data.get('notes') || null,
      topic: data.get('topic') || null,
      exchange_mode: data.get('exchange_mode') || 'online',
      location: data.get('location') || null,
    } }), 'Session scheduled.')
  }

  async function rescheduleSession(session) {
    const sessionDate = window.prompt('New date (YYYY-MM-DD)', session.session_date || '')
    if (!sessionDate) return
    const startTime = window.prompt('New start time (HH:MM)', session.start_time?.slice(0, 5) || '')
    const endTime = window.prompt('New end time (HH:MM)', session.end_time?.slice(0, 5) || '')
    if (!startTime || !endTime) return
    await perform(() => api(`/api/sessions/${session.id}`, { method: 'PATCH', body: {
      session_date: sessionDate,
      start_time: startTime,
      end_time: endTime,
    } }), 'Session rescheduled.')
  }

  async function cancelSession(session) {
    if (!window.confirm('Cancel this exchange session?')) return
    await perform(() => api(`/api/sessions/${session.id}`, { method: 'DELETE' }), 'Session cancelled.')
  }

  async function completeSession(session) {
    setBusy(true)
    setError('')
    try {
      const result = await api(`/api/sessions/${session.id}/complete`, { method: 'PATCH' })
      setNotice(result.status === 'completed'
        ? 'Both students confirmed. Your exchanged skills are now on your teaching lists.'
        : 'Your confirmation is saved. The exchange completes when your partner confirms too.')
      await loadWorkspace()
    } catch (problem) {
      setError(problem.message)
    } finally {
      setBusy(false)
    }
  }

  async function submitAssessment(event) {
    event.preventDefault()
    const data = new FormData(event.currentTarget)
    await perform(() => api('/api/assessments', { method: 'POST', body: {
      session_id: modal.session.id,
      skill_id: Number(data.get('skill_id')),
      before_score: Number(data.get('before_score')),
      after_score: Number(data.get('after_score')),
      goal_achieved: data.get('goal_achieved') === 'on',
    } }), 'Assessment recorded. View your score changes in Learning progress.')
  }

  async function submitReview(event) {
    event.preventDefault()
    const data = new FormData(event.currentTarget)
    await perform(() => api('/api/reviews', { method: 'POST', body: {
      session_id: modal.session.id,
      reviewed_user_id: modal.session.partner_user_id === user.id ? modal.session.user_id : modal.session.partner_user_id,
      communication: Number(data.get('communication')),
      teaching_quality: Number(data.get('teaching_quality')),
      helpfulness: Number(data.get('helpfulness')),
      feedback: data.get('feedback') || null,
    } }), 'Thanks for sharing your feedback.')
  }

  if (!token) {
    return <AuthScreen mode={authMode} setMode={setAuthMode} values={auth} setValues={setAuth} submit={submitAuth} busy={busy} error={error} />
  }

  const pendingIncoming = requests.filter((request) => request.receiver_id === user?.id && request.status === 'pending').length
  const unreadMessages = conversations.reduce((total, conversation) => total + conversation.unread_count, 0)
  const activeConversation = conversations.find((conversation) => conversation.user.id === activeConversationId)

  return (
    <div className="app-shell">
      <aside className={`sidebar ${mobileNav ? 'sidebar-open' : ''}`}>
        <a className="brand" href="#home" onClick={(event) => { event.preventDefault(); setActive('discover') }}>
          <span className="brand-mark"><ArrowUpRight size={20} strokeWidth={2.6} /></span>
          <span>skill<span className="brand-light">swap</span></span>
        </a>
        <div className="workspace-label">YOUR WORKSPACE</div>
        <nav className="primary-nav" aria-label="Main navigation">
          {navItems.map(({ id, label, icon: Icon }) => (
            <button key={id} className={`nav-link ${active === id ? 'active' : ''}`} onClick={() => { setActive(id); setMobileNav(false) }}>
              <Icon size={18} strokeWidth={1.8} /> <span>{label}</span>
              {id === 'exchanges' && pendingIncoming > 0 && <span className="nav-count">{pendingIncoming}</span>}
              {id === 'messages' && unreadMessages > 0 && <span className="nav-count">{unreadMessages}</span>}
            </button>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <div className="sidebar-note">
            <div className="note-icon"><Sparkles size={16} /></div>
            <p>Every skill has a story.<br /><strong>Trade yours forward.</strong></p>
          </div>
          <button className="nav-link" onClick={() => setActive('profile')}><Settings2 size={18} /> <span>Settings</span></button>
          <button className="nav-link signout-link" onClick={signOut}><LogOut size={18} /> <span>Sign out</span></button>
        </div>
      </aside>

      <main className="main-area">
        <header className="topbar">
          <button className="mobile-menu icon-button" title="Open menu" onClick={() => setMobileNav(!mobileNav)}><Menu size={20} /></button>
          <div className="crumb"><span>Workspace</span><span className="crumb-slash">/</span><strong>{navItems.find((item) => item.id === active)?.label || 'Profile'}</strong></div>
          <div className="top-actions">
            <span className="date-label">A little progress, every day.</span>
            <div className="notification-wrap">
              <button className="icon-button notification-button" title="Notifications" onClick={() => setNotificationOpen(!notificationOpen)}><Bell size={18} />{notifications.unread_count > 0 && <i />}</button>
              {notificationOpen && <div className="notification-popover"><div className="notification-heading"><strong>Activity</strong><span>{notifications.unread_count ? `${notifications.unread_count} new` : 'All caught up'}</span></div>{notifications.items.length ? notifications.items.map((item) => <button className={`notification-item ${item.is_read ? '' : 'unread'}`} key={item.id} onClick={() => readNotification(item)}><span className={`notification-dot ${item.type}`} /><span><strong>{item.message}</strong><small>{new Date(item.created_at).toLocaleString()}</small></span></button>) : <p className="notification-empty">Your updates will show up here.</p>}</div>}
            </div>
            <button className="user-menu" onClick={() => setActive('profile')}>
              <span className="avatar avatar-small">{initials(user?.name)}</span>
              <span className="user-menu-name">{user?.name?.split(' ')[0]}</span>
              <ChevronDown size={14} />
            </button>
          </div>
        </header>

        <div className="page-content">
          {error && <div className="alert alert-error"><CircleHelp size={16} />{error}<button onClick={() => setError('')} aria-label="Dismiss"><X size={15} /></button></div>}
          {active === 'discover' && <DiscoverPage user={user} matches={matches} requests={requests} sessions={sessions} goals={learningGoals} reminders={reminders} mySkills={mySkills} onSkills={() => setActive('skills')} onGoals={() => setActive('goals')} onRequest={requestMatch} busy={busy} />}
          {active === 'skills' && <SkillsPage skills={skills} mine={mySkills} form={skillForm} setForm={setSkillForm} addSkill={addSkill} removeSkill={removeSkill} busy={busy} />}
          {active === 'goals' && <LearningGoalsPage skills={skills} goals={learningGoals} form={goalForm} setForm={setGoalForm} onCreate={createLearningGoal} onUpdate={updateLearningGoal} onDelete={deleteLearningGoal} busy={busy} />}
          {active === 'individual-learning' && <IndividualLearningPage skills={skills} currentUser={user} />}
          {active === 'progress' && <LearningProgressPage progress={learningProgress} />}
          {active === 'learning-groups' && <LearningGroupsPage skills={skills} user={user} />}
          {active === 'group-sessions' && <GroupSessionsPage user={user} />}
          {active === 'exchanges' && <ExchangesPage requests={requests} sessions={sessions} currentUser={user} onChange={changeRequest} onSchedule={(request) => { setModalError(''); setModal({ kind: 'schedule', request }) }} onSessionReschedule={rescheduleSession} onSessionCancel={cancelSession} onSessionComplete={completeSession} onReview={(session) => { setModalError(''); setModal({ kind: 'review', session }) }} busy={busy} />}
          {active === 'messages' && <MessagesPage conversations={conversations} activeConversation={activeConversation} activeId={activeConversationId} thread={thread} currentUser={user} onSelect={openConversation} onSend={sendMessage} busy={busy} />}
          {active === 'leaderboard' && <LeaderboardPage />}
          {active === 'badges' && <BadgesPage />}
          {active === 'resources' && <ResourcesPage skills={skills} currentUser={user} />}
          {active === 'profile' && <ProfilePage user={user} form={profileForm} setForm={setProfileForm} save={saveProfile} busy={busy} />}
        </div>
        <footer className="page-footer"><span>SKILLSWAP</span><span>Give knowledge. Get momentum.</span><span><GraduationCap size={15} /> Learn in both directions</span></footer>
      </main>

      {modal && <Modal modal={modal} skills={skills} close={() => { setModal(null); setModalError('') }} schedule={scheduleSession} assessment={submitAssessment} review={submitReview} busy={busy} error={modalError} />}
      {notice && <div className="toast"><span className="toast-check"><Check size={15} /></span>{notice}</div>}
    </div>
  )
}

function AuthScreen({ mode, setMode, values, setValues, submit, busy, error }) {
  const registering = mode === 'register'
  return (
    <main className="auth-layout">
      <section className="auth-story">
        <div className="story-top"><span className="brand-mark"><ArrowUpRight size={20} strokeWidth={2.6} /></span><span className="story-brand">skill<span>swap</span></span><span className="story-edition">A COMMUNITY OF CURIOSITY</span></div>
        <div className="story-copy">
          <div className="eyebrow"><span /> KNOW MORE, TOGETHER</div>
          <h1>Trade what<br />you know for<br /><em>what's next.</em></h1>
          <p>Meet people who can teach you something new, and pass your own know-how along the way.</p>
          <div className="story-stat"><div className="stat-avatars"><span>AM</span><span>JR</span><span>SK</span><span>+</span></div><span>Good things happen when skills meet.</span></div>
        </div>
        <div className="story-bottom"><span>01 — GIVE A LITTLE</span><span>02 — LEARN A LOT</span><span>03 — KEEP GOING</span></div>
        <div className="story-graphic" aria-hidden="true"><div className="graphic-orbit orbit-one" /><div className="graphic-orbit orbit-two" /><div className="graphic-core"><Sparkles size={28} /></div><span className="graphic-word word-one">teach</span><span className="graphic-word word-two">learn</span><span className="graphic-word word-three">repeat</span></div>
      </section>
      <section className="auth-panel">
        <div className="auth-panel-top"><span>Already part of the exchange?</span><button className="text-button" onClick={() => setMode(registering ? 'login' : 'register')}>{registering ? 'Sign in' : 'Create account'} <ArrowRight size={14} /></button></div>
        <form className="auth-form" onSubmit={submit}>
          <span className="form-kicker">{registering ? 'START YOUR EXCHANGE' : 'WELCOME BACK'}</span>
          <h2>{registering ? 'Make room for a new skill.' : 'Pick up where you left off.'}</h2>
          <p className="form-subtitle">{registering ? 'Your next favorite thing could come from someone nearby.' : 'Your next learning moment is waiting.'}</p>
          {error && <div className="alert alert-error"><CircleHelp size={16} />{error}</div>}
          {registering && <label className="field-label">Your name<input required autoComplete="name" value={values.name} onChange={(event) => setValues({ ...values, name: event.target.value })} placeholder="e.g. Alex Morgan" /></label>}
          <label className="field-label">Email address<input required type="email" autoComplete="email" value={values.email} onChange={(event) => setValues({ ...values, email: event.target.value })} placeholder="you@example.com" /></label>
          <label className="field-label">Password<input required type="password" minLength="8" autoComplete={registering ? 'new-password' : 'current-password'} value={values.password} onChange={(event) => setValues({ ...values, password: event.target.value })} placeholder="At least 8 characters" /></label>
          <button className="button button-dark auth-submit" disabled={busy}>{busy ? 'One moment…' : registering ? 'Create your account' : 'Sign in'}<ArrowRight size={17} /></button>
          <div className="auth-footnote"><span>By continuing, you join a community built on mutual respect.</span><span>Secure sign-in <Check size={13} /></span></div>
        </form>
        <div className="auth-panel-bottom">NO CV REQUIRED. JUST CURIOSITY.</div>
      </section>
    </main>
  )
}

function DiscoverPage({ user, matches, requests, sessions, goals, reminders, mySkills, onSkills, onGoals, onRequest, busy }) {
  const firstName = user?.name?.split(' ')[0] || 'there'
  const upcoming = sessions.filter((session) => session.status === 'scheduled').slice(0, 2)
  const hasSkills = mySkills.teach.length > 0 || mySkills.learn.length > 0
  const [skillSearch, setSkillSearch] = useState('')
  const [reciprocalOnly, setReciprocalOnly] = useState(false)
  const filteredMatches = matches.filter((match) => {
    const text = [match.user.name, match.reason, ...(match.can_teach_you || []), ...(match.can_learn_from_you || [])].join(' ').toLowerCase()
    return (!skillSearch || text.includes(skillSearch.toLowerCase())) && (!reciprocalOnly || match.reciprocal)
  })
  return (
    <>
      <section className="welcome-band">
        <div><div className="eyebrow"><span /> YOUR EXCHANGE IS TAKING SHAPE</div><h1>Good things grow<br />when skills <em>circulate.</em></h1><p>Welcome in, {firstName}. Here's where curiosity can take you next.</p></div>
        <div className="welcome-art"><div className="art-ring ring-a" /><div className="art-ring ring-b" /><div className="art-letter">↗</div><div className="art-label">YOU'RE IN<br />GOOD COMPANY</div></div>
        <div className="welcome-index">FIELD NOTES<br /><strong>NO. 001</strong></div>
      </section>
      <div className="stat-strip">
        <Stat icon={Users} label="Good-fit people" value={matches.length} detail="based on your skill mix" tone="mint" />
        <Stat icon={MessageCircle} label="Open requests" value={requests.filter((item) => item.status === 'pending').length} detail="keep the conversation going" tone="coral" />
        <Stat icon={CalendarDays} label="Sessions ahead" value={sessions.filter((item) => item.status === 'scheduled').length} detail="time well spent" tone="blue" />
        <Stat icon={GraduationCap} label="Exchanges completed" value={user?.completed_sessions || 0} detail="knowledge passed along" tone="yellow" />
      </div>


      <div className="section-heading"><div><span className="section-index">01 / PEOPLE TO MEET</span><h2>Worth learning from</h2></div><span className="section-aside"><Sparkles size={15} /> Ranked for mutual fit</span></div>
      <div className="form-pair"><label className="field-label">Search by skill or name<input value={skillSearch} onChange={(event) => setSkillSearch(event.target.value)} placeholder="Python, Photoshop…" /></label><label className="check-label"><input type="checkbox" checked={reciprocalOnly} onChange={(event) => setReciprocalOnly(event.target.checked)} /> Reciprocal exchanges only</label></div>
      {!filteredMatches.length ? <div className="recommendation-empty"><EmptyState icon={Search} title={hasSkills ? 'No skill matches found' : 'Set up your skill profile'} body={hasSkills ? 'Try another search or adjust reciprocal-only filtering.' : 'Add at least one skill you can teach or want to learn. We’ll look for members with the matching skill in the opposite direction.'} /><button className="button button-outline" onClick={onSkills}><BookOpen size={15} /> {hasSkills ? 'Update my skills' : 'Add my skills'}</button></div> : (
        <div className="match-grid">{filteredMatches.slice(0, 8).map((match) => <MatchCard key={match.user.id} match={match} onRequest={onRequest} busy={busy} />)}</div>
      )}
      <div className="below-grid">
        <section className="panel recent-panel"><div className="panel-heading"><div><span className="section-index">02 / YOUR EXCHANGE</span><h3>Recent requests</h3></div><button className="subtle-link" onClick={() => window.dispatchEvent(new CustomEvent('navigate', { detail: 'exchanges' }))}>View all <ArrowRight size={14} /></button></div>
          {requests.slice(0, 3).map((request) => <RequestRow key={request.id} request={request} currentUser={user} compact />)}
          {!requests.length && <p className="quiet-empty">No requests yet. A good conversation starts with one.</p>}
        </section>
        <section className="panel next-panel"><div className="panel-heading"><div><span className="section-index">03 / COMING UP</span><h3>On your calendar</h3></div><CalendarDays size={18} className="muted-icon" /></div>
          {upcoming.length ? upcoming.map((session) => <div className="mini-session" key={session.id}><div className="mini-date"><span>{new Date(`${session.session_date}T12:00:00`).toLocaleDateString('en', { month: 'short' }).toUpperCase()}</span><strong>{new Date(`${session.session_date}T12:00:00`).getDate()}</strong></div><div><strong>Skill exchange with {session.partner_name}</strong><span>{session.start_time?.slice(0, 5)} · {session.status}</span></div><ArrowRight size={15} /></div>) : <p className="quiet-empty">No sessions booked. Accept a request to make time for one.</p>}
        </section>
      </div>
    </>
  )
}

function Stat({ icon: Icon, label, value, detail, tone }) {
  return <div className="stat-item"><span className={`stat-icon ${tone}`}><Icon size={17} /></span><div><span className="stat-label">{label}</span><div className="stat-main"><strong>{value}</strong><span>{detail}</span></div></div></div>
}

function MatchCard({ match, onRequest, busy }) {
  const color = ['lavender', 'mint', 'peach', 'sky'][match.user.id % 4]
  const [profileOpen, setProfileOpen] = useState(false)
  const [publicProfile, setPublicProfile] = useState(null)
  const [profileError, setProfileError] = useState('')
  async function viewProfile() {
    setProfileError('')
    try {
      setPublicProfile(await api(`/api/learning/profile/${match.user.id}`))
      setProfileOpen(true)
    } catch (problem) {
      setProfileError(problem.message)
    }
  }
  return <article className="match-card"><div className="match-top"><span className={`avatar avatar-large ${color}`}>{initials(match.user.name)}</span><div className="match-score"><Sparkles size={13} /><strong>{Math.round(match.score)}%</strong><span>fit</span></div></div>
    <div className="match-person"><h3>{match.user.name}</h3><span>{match.user.department || match.user.location || 'Open to learning anywhere'}{match.user.year_of_study ? ` · ${match.user.year_of_study}` : ''}</span></div>
    <p className="match-bio">{match.user.bio || 'Curious, generous with what they know, and ready to learn something new.'}</p>
    <div className="skill-trade"><div><span className="trade-label"><ArrowDownLeft size={13} /> CAN TEACH YOU</span><strong>{match.can_teach_you.join(', ') || 'A new perspective'}</strong></div><div><span className="trade-label"><ArrowUpRight size={13} /> CAN LEARN FROM YOU</span><strong>{match.can_learn_from_you.join(', ') || 'Something you know'}</strong></div></div>
    {profileError && <p className="alert alert-error">{profileError}</p>}
    {profileOpen && publicProfile && <div className="match-profile-preview"><strong>{publicProfile.department || 'Student'}</strong>{publicProfile.preferred_communication && <span> · {publicProfile.preferred_communication}</span>}<p>{publicProfile.skills_to_teach?.map((skill) => `${skill.name} (${skill.proficiency})`).join(', ')}</p></div>}
    <div className="match-card-bottom"><span className="rating"><Star size={14} fill="currentColor" /> {match.user.rating ? Number(match.user.rating).toFixed(1) : 'New'} <span>· {match.user.completed_sessions} sessions</span></span><div className="goal-actions"><button className="button button-small button-outline" onClick={viewProfile} disabled={busy}>View profile</button><button className="button button-small" onClick={() => onRequest(match)} disabled={busy}><span>Propose exchange</span><ArrowRight size={15} /></button></div></div>
  </article>
}

function SkillsPage({ skills, mine, form, setForm, addSkill, removeSkill, busy }) {
  const categories = [...new Set(skills.map((skill) => skill.category).filter(Boolean))]
  const [skillSearch, setSkillSearch] = useState('')
  const [suggestion, setSuggestion] = useState({ name: '', category: '' })
  const [skillNotice, setSkillNotice] = useState('')
  async function suggestSkill(event) {
    event.preventDefault()
    setSkillNotice('')
    try {
      await api('/api/skills/suggest', { method: 'POST', body: suggestion })
      setSkillNotice('Skill suggestion submitted.')
      setSuggestion({ name: '', category: '' })
    } catch (problem) {
      setSkillNotice(problem.message)
    }
  }
  return <>
    <PageIntro eyebrow="YOUR KNOW-HOW, IN MOTION" title={<>A little to give.<br /><em>A lot to discover.</em></>} text="Build a clear picture of what you can share and what you'd love to learn. Better signals make better matches." />
    <div className="skills-columns">
      <SkillColumn title="I can teach" subtitle="Pass along something you know." tone="teach" items={mine.teach} skills={skills} form={form} setForm={setForm} onSubmit={(event) => addSkill('teach', event)} onRemove={(id) => removeSkill('teach', id)} categories={categories} busy={busy} />
      <SkillColumn title="I want to learn" subtitle="Name the next thing you're curious about." tone="learn" items={mine.learn} skills={skills} form={form} setForm={setForm} onSubmit={(event) => addSkill('learn', event)} onRemove={(id) => removeSkill('learn', id)} categories={categories} busy={busy} />
    </div>
    <form className="panel resource-form" onSubmit={suggestSkill}>
      <div className="panel-heading"><div><span className="section-index">CAN'T FIND A SKILL?</span><h3>Suggest a new skill</h3></div></div>
      <div className="form-pair"><label className="field-label">Skill name<input required minLength="2" value={suggestion.name} onChange={(event) => setSuggestion({ ...suggestion, name: event.target.value })} /></label><label className="field-label">Category<input value={suggestion.category} onChange={(event) => setSuggestion({ ...suggestion, category: event.target.value })} /></label></div>
      <button className="button button-outline" disabled={busy}>Submit suggestion</button>
      {skillNotice && <p>{skillNotice}</p>}
    </form>
    <div className="skills-tip"><span className="tip-mark"><Sparkles size={16} /></span><div><strong>Specific skills make stronger matches.</strong><span>Try “portrait photography” or “conversation in Spanish” when you refine your profile.</span></div><span className="tip-count">{mine.teach.length + mine.learn.length} / 6<br /><small>GOOD START</small></span></div>
  </>
}

function LearningGoalsPage({ skills, goals, form, setForm, onCreate, onUpdate, onDelete, busy }) {
  const proficiencyLevels = ['Beginner', 'Intermediate', 'Advanced', 'Expert']
  const activeGoals = goals.filter((goal) => goal.status === 'active')
  return <>
    <PageIntro eyebrow="A DIRECTION FOR YOUR CURIOSITY" title={<>Make a little plan.<br /><em>Build toward something.</em></>} text="Choose a skill, set a level to reach, and give yourself a date to aim for. Your goals stay private to your account." />
    <section className="goal-create panel">
      <div className="panel-heading"><div><span className="section-index">START WITH A NEXT STEP</span><h3>New learning goal</h3></div><span className="edit-mark"><GraduationCap size={18} /></span></div>
      <form className="goal-form" onSubmit={onCreate}>
        <label className="field-label">Skill<select required value={form.skill_id} onChange={(event) => setForm({ ...form, skill_id: event.target.value })}><option value="">Choose a skill</option>{skills.map((skill) => <option key={skill.id} value={skill.id}>{skill.name}</option>)}</select></label>
        <label className="field-label">Current level<select required value={form.current_proficiency} onChange={(event) => setForm({ ...form, current_proficiency: event.target.value })}>{proficiencyLevels.map((level) => <option key={level}>{level}</option>)}</select></label>
        <label className="field-label">Target level<select required value={form.target_proficiency} onChange={(event) => setForm({ ...form, target_proficiency: event.target.value })}>{proficiencyLevels.map((level) => <option key={level}>{level}</option>)}</select></label>
        <label className="field-label">Target date<input type="date" required min={new Date().toISOString().slice(0, 10)} value={form.target_date} onChange={(event) => setForm({ ...form, target_date: event.target.value })} /></label>
        <label className="field-label goal-description">Description<textarea rows="2" maxLength="2000" value={form.description} onChange={(event) => setForm({ ...form, description: event.target.value })} placeholder="What would you like to be able to do? (optional)" /></label>
        <label className="field-label goal-description">Milestones<textarea rows="2" maxLength="1000" value={(form.milestones || []).join('\n')} onChange={(event) => setForm({ ...form, milestones: event.target.value.split('\n').map((item) => item.trim()).filter(Boolean) })} placeholder="One milestone per line (optional)" /></label>
        <button className="button button-dark goal-submit" disabled={busy || !form.skill_id}>Create goal <Plus size={15} /></button>
      </form>
    </section>
    <div className="section-heading goal-list-heading"><div><span className="section-index">YOUR LEARNING PATH</span><h2>Goals in progress</h2></div><span className="section-aside">{activeGoals.length} active</span></div>
    <section className="goal-list">
      {goals.map((goal) => <article className={`goal-card ${goal.status}`} key={goal.id}>
        <div className="goal-card-top"><div className="goal-skill-mark"><BookOpen size={17} /></div><span className={`status-pill ${goal.status}`}>{goal.status}</span><button className="chip-remove goal-delete" title={`Delete ${goal.skill_name} goal`} onClick={() => onDelete(goal.id)} disabled={busy}><X size={15} /></button></div>
        <h3>{goal.skill_name}</h3>
        {goal.description && <p className="goal-description-text">{goal.description}</p>}
        {!!goal.milestones?.length && <div className="goal-milestones"><small>MILESTONES</small>{goal.milestones.map((milestone) => <span key={milestone}>• {milestone}</span>)}</div>}
        <div className="goal-levels"><span><small>FROM</small>{goal.current_proficiency}</span><ArrowRight size={15} /><span><small>TOWARD</small>{goal.target_proficiency}</span><span className="goal-due"><small>TARGET DATE</small>{new Date(`${goal.target_date}T12:00:00`).toLocaleDateString('en', { month: 'short', day: 'numeric', year: 'numeric' })}</span></div>
        <div className="goal-progress-meta"><span>Estimated progress</span><strong>{goal.progress_percentage}%</strong></div><div className="goal-progress-track"><span style={{ width: `${goal.progress_percentage}%` }} /></div>
        {goal.status === 'active' && <div className="goal-actions"><label className="goal-level-update">Current level<select value={goal.current_proficiency} onChange={(event) => onUpdate(goal.id, { current_proficiency: event.target.value })} disabled={busy}>{proficiencyLevels.filter((level) => proficiencyLevels.indexOf(level) < proficiencyLevels.indexOf(goal.target_proficiency)).map((level) => <option key={level}>{level}</option>)}</select></label><button className="button button-small button-outline" onClick={() => onUpdate(goal.id, { status: 'paused' })} disabled={busy}>Pause</button><button className="button button-small" onClick={() => onUpdate(goal.id, { status: 'completed' })} disabled={busy}><Check size={14} /> Complete</button></div>}
        {goal.status === 'paused' && <button className="button button-small button-outline goal-resume" onClick={() => onUpdate(goal.id, { status: 'active' })} disabled={busy}>Resume goal</button>}
      </article>)}
      {!goals.length && <EmptyState icon={GraduationCap} title="Your learning path starts here" body="Create a goal above to give your curiosity a direction and a date to work toward." />}
    </section>
  </>
}

function IndividualLearningPage({ skills, currentUser }) {
  const [skillId, setSkillId] = useState('')
  const [teachers, setTeachers] = useState([])
  const [requests, setRequests] = useState([])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  async function loadRequests() {
    setRequests(await api('/api/learning/individual-requests'))
  }
  useEffect(() => { loadRequests().catch((problem) => setError(problem.message)) }, [])
  async function findTeachers(event) {
    event?.preventDefault()
    if (!skillId) return
    setBusy(true); setError('')
    try { setTeachers(await api(`/api/learning/teachers?skill_id=${skillId}`)) }
    catch (problem) { setError(problem.message) }
    finally { setBusy(false) }
  }
  async function requestTeacher(teacher) {
    setBusy(true); setError('')
    try {
      await api('/api/learning/individual-requests', { method: 'POST',
        body: { teacher_id: teacher.user_id, skill_id: Number(skillId), message: 'I would like to arrange an individual learning session.' } })
      setNotice('Learning request sent.')
      await loadRequests()
    } catch (problem) { setError(problem.message) }
    finally { setBusy(false) }
  }
  async function decide(request, status) {
    setBusy(true); setError('')
    try {
      const body = { status }
      if (status === 'accepted') {
        const date = window.prompt('Session date (YYYY-MM-DD)')
        const start = window.prompt('Start time (HH:MM)')
        const end = window.prompt('End time (HH:MM)')
        if (!date || !start || !end) throw new Error('Date and time are required to accept')
        body.session_date = date
        body.start_time = start
        body.end_time = end
        body.meeting_link = window.prompt('Meeting link (optional)') || null
      }
      await api(`/api/learning/individual-requests/${request.id}`, { method: 'PATCH', body })
      setNotice(status === 'accepted' ? 'Request accepted and session scheduled.' : `Request ${status}.`)
      await loadRequests()
    } catch (problem) { setError(problem.message) }
    finally { setBusy(false) }
  }

  return <>
    <PageIntro eyebrow="ONE-TO-ONE LEARNING" title={<>Learn directly from<br /><em>someone who knows.</em></>} text="Choose a skill, find a teacher, send a request, and schedule an individual session." />
    {error && <div className="alert alert-error" role="alert">{error}</div>}
    {notice && <div className="alert" role="status">{notice}</div>}
    <form className="panel resource-form" onSubmit={findTeachers}>
      <label className="field-label">Skill<select required value={skillId} onChange={(event) => setSkillId(event.target.value)}><option value="">Choose a skill</option>{skills.map((skill) => <option key={skill.id} value={skill.id}>{skill.name}</option>)}</select></label>
      <button className="button button-dark" disabled={busy || !skillId}>Find teachers <Search size={15} /></button>
    </form>
    <div className="resource-grid">{teachers.map((teacher) => <article className="panel resource-card" key={teacher.user_id}>
      <span className="section-index">{teacher.proficiency} · {teacher.rating}/5</span>
      <h3>{teacher.name}</h3><p>{teacher.bio || 'Available for individual learning.'}</p>
      <p>{teacher.location || 'Location not specified'} · {teacher.completed_sessions} completed sessions</p>
      <button className="button button-small" onClick={() => requestTeacher(teacher)} disabled={busy}>Send learning request</button>
    </article>)}</div>
    {!teachers.length && skillId && <p className="quiet-empty">No teachers found for this skill.</p>}
    <div className="panel"><div className="panel-heading"><div><span className="section-index">REQUESTS</span><h3>Sent and received</h3></div></div>
      {requests.map((request) => <article className="goal-row" key={request.id}>
        <div><strong>{request.skill_name}</strong><p>{request.learner_name} → {request.teacher_name} · {request.status}</p></div>
        {request.status === 'pending' && request.teacher_id === currentUser?.id && <div className="goal-actions">
          <button className="button button-small" onClick={() => decide(request, 'accepted')} disabled={busy}>Accept</button>
          <button className="button button-small button-outline" onClick={() => decide(request, 'declined')} disabled={busy}>Decline</button>
        </div>}
        {request.status === 'pending' && request.learner_id === currentUser?.id && <button className="button button-small button-outline" onClick={() => decide(request, 'cancelled')} disabled={busy}>Cancel</button>}
        {request.status === 'accepted' && request.session_id && <p>Scheduled session #{request.session_id}</p>}
      </article>)}
      {!requests.length && <p className="quiet-empty">No individual learning requests yet.</p>}
    </div>
  </>
}

function LearningProgressPage({ progress }) {
  const { summary, items } = progress
  return <>
    <PageIntro eyebrow="THE WORK IS ADDING UP" title={<>Small steps.<br /><em>Visible progress.</em></>} text="Your session assessments show what changed from before to after. Improvements are shown as points on the 0–100 score scale." />
    <div className="progress-summary-grid">
      <ProgressMetric label="Assessments" value={summary.assessment_count} detail="completed learning checks" tone="mint" />
      <ProgressMetric label="Average before" value={`${summary.average_before_score}%`} detail="starting score" tone="coral" />
      <ProgressMetric label="Average after" value={`${summary.average_after_score}%`} detail="latest score" tone="blue" />
      <ProgressMetric label="Average improvement" value={`${summary.average_improvement_points > 0 ? '+' : ''}${summary.average_improvement_points} pp`} detail={`${summary.positive_improvements} positive changes`} tone="yellow" />
      <ProgressMetric label="Individual sessions" value={summary.completed_individual_sessions || 0} detail="completed" tone="blue" />
      <ProgressMetric label="Group memberships" value={summary.group_memberships || 0} detail="active groups" tone="mint" />
      <ProgressMetric label="Completed goals" value={summary.completed_learning_goals || 0} detail="learning goals" tone="coral" />
    </div>
    <div className="section-heading progress-heading"><div><span className="section-index">YOUR SESSION CHECK-INS</span><h2>Before and after</h2></div><span className="section-aside">0–100 score scale</span></div>
    <section className="assessment-history">
      {items.map((item) => <article className="assessment-row" key={item.id}>
        <div className="assessment-skill"><span className="assessment-icon"><BookOpen size={17} /></span><div><strong>{item.skill_name}</strong><small>{new Date(item.created_at).toLocaleDateString('en', { month: 'short', day: 'numeric', year: 'numeric' })}</small></div></div>
        <div className="assessment-scores"><div><small>BEFORE</small><strong>{item.before_score}</strong></div><ArrowRight size={16} /><div><small>AFTER</small><strong>{item.after_score}</strong></div></div>
        <div className={`assessment-change ${item.improvement_points > 0 ? 'positive' : item.improvement_points < 0 ? 'negative' : ''}`}><span>{item.improvement_points > 0 ? '+' : ''}{item.improvement_points} pp</span><small>score change</small></div>
        <div className="assessment-change"><span>{item.improvement_percentage > 0 ? '+' : ''}{item.improvement_percentage}%</span><small>percentage change</small></div>
        <span className={`assessment-goal ${item.goal_achieved ? 'achieved' : ''}`}>{item.goal_achieved ? 'Goal reached' : 'Recorded'}</span>
      </article>)}
      {!items.length && <EmptyState icon={TrendingUp} title="Your progress starts with a check-in" body="After a session is marked complete, record before and after scores from Sessions → Completed → Add outcome. Your results will appear here." />}
    </section>
  </>
}

function GroupSessionsPage({ user }) {
  const [groups, setGroups] = useState([])
  const [sessions, setSessions] = useState([])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  async function load() {
    setBusy(true); setError('')
    try {
      const mine = await api('/api/learning/groups/mine')
      setGroups(mine)
      const grouped = await Promise.all(mine.map(async (group) => ({
        group,
        sessions: await api(`/api/learning/groups/${group.id}/sessions`),
      })))
      setSessions(grouped.flatMap(({ group, sessions: items }) => items.map((item) => ({ ...item, group }))))
    } catch (problem) { setError(problem.message) }
    finally { setBusy(false) }
  }
  useEffect(() => { load() }, [])

  async function register(session) {
    setBusy(true); setError('')
    try {
      await api(`/api/learning/groups/sessions/${session.id}/attend`, { method: 'POST' })
      setNotice('Participation registered.')
      await load()
    } catch (problem) { setError(problem.message) }
    finally { setBusy(false) }
  }
  async function unregister(session) {
    setBusy(true); setError('')
    try {
      await api(`/api/learning/groups/sessions/${session.id}/attend`, { method: 'DELETE' })
      setNotice('Participation cancelled.')
      await load()
    } catch (problem) { setError(problem.message) }
    finally { setBusy(false) }
  }
  async function confirm(session, participant, attended) {
    setBusy(true); setError('')
    try {
      await api(`/api/learning/groups/sessions/${session.id}/participants/${participant.user_id}/attendance`, {
        method: 'PATCH', body: { attended },
      })
      setNotice(attended ? 'Attendance confirmed.' : 'Attendance removed.')
      await load()
    } catch (problem) { setError(problem.message) }
    finally { setBusy(false) }
  }
  async function complete(session) {
    setBusy(true); setError('')
    try {
      await api(`/api/learning/groups/sessions/${session.id}/complete`, { method: 'PATCH' })
      setNotice('Session completed.')
      await load()
    } catch (problem) { setError(problem.message) }
    finally { setBusy(false) }
  }

  const upcoming = sessions.filter((session) => session.status === 'scheduled')
  const completed = sessions.filter((session) => session.status === 'completed')
  return <>
    <PageIntro eyebrow="LEARN TOGETHER, ON TIME" title={<>Every group session<br /><em>has a next step.</em></>} text="Register for sessions, see participants, and let hosts verify real attendance." />
    {error && <div className="alert alert-error" role="alert">{error}</div>}
    {notice && <div className="alert" role="status">{notice}</div>}
    <div className="section-heading"><h2>Upcoming sessions</h2></div>
    <div className="resource-grid">{upcoming.map((session) => <article className="panel resource-card" key={session.id}>
      <span className="section-index">{session.group.name} · Hosted by {session.host_name}</span>
      <h3>{session.title}</h3><p>{session.description || 'No session description.'}</p>
      <p>{session.date} · {session.start_time?.slice(0,5)}–{session.end_time?.slice(0,5)}</p>
      {session.meeting_link && <a href={session.meeting_link} target="_blank" rel="noreferrer">Open meeting link <ArrowRight size={14} /></a>}
      <p>{session.registered_count} registered · {session.attendee_count} attended</p>
      {session.registered ? <button className="button button-small button-outline" onClick={() => unregister(session)} disabled={busy}>Cancel registration</button>
        : <button className="button button-small" onClick={() => register(session)} disabled={busy}>Register</button>}
      {session.host_id === user?.id && <div className="group-member-list">{session.participants.map((participant) => <div className="group-member" key={participant.user_id}>
        <strong>{participant.name}</strong>
        {participant.registered && <button className="button button-small" onClick={() => confirm(session, participant, !participant.attended)} disabled={busy}>
          {participant.attended ? 'Remove attendance' : 'Confirm attendance'}
        </button>}
      </div>)}</div>}
      {session.host_id === user?.id && <button className="button button-small" onClick={() => complete(session)} disabled={busy}>Mark completed</button>}
    </article>)}</div>
    {!upcoming.length && <p className="quiet-empty">No upcoming group sessions.</p>}
    <div className="section-heading"><h2>Completed sessions</h2></div>
    <div className="resource-grid">{completed.map((session) => <article className="panel resource-card" key={session.id}>
      <span className="section-index">{session.group.name} · Completed</span><h3>{session.title}</h3>
      <p>{session.date} · {session.attendee_count} verified attendees</p>
    </article>)}</div>
    {!completed.length && <p className="quiet-empty">No completed group sessions.</p>}
  </>
}

function LearningGroupsPage({ skills, user }) {
  const [groups, setGroups] = useState([])
  const [myGroups, setMyGroups] = useState([])
  const [selectedGroup, setSelectedGroup] = useState(null)
  const [members, setMembers] = useState([])
  const [posts, setPosts] = useState([])
  const [groupSessions, setGroupSessions] = useState([])
  const [reactedPosts, setReactedPosts] = useState({})
  const [view, setView] = useState('available')
  const [busy, setBusy] = useState(false)
  const [pageError, setPageError] = useState('')
  const [groupForm, setGroupForm] = useState({ skill_id: '', name: '', level: 'All levels', description: '' })
  const [progressValue, setProgressValue] = useState(0)

  async function loadGroups() {
    const [available, joined] = await Promise.all([
      api('/api/learning/groups'),
      api('/api/learning/groups/mine'),
    ])
    setGroups(available)
    setMyGroups(joined)
    return { available, joined }
  }

  useEffect(() => {
    loadGroups().catch((problem) => setPageError(problem.message))
  }, [])

  async function openGroup(group) {
    setSelectedGroup(group)
    setMembers([])
    setPosts([])
    setGroupSessions([])
    setReactedPosts({})
    setProgressValue(0)
    setPageError('')
    setBusy(true)
    try {
      const [groupMembers, groupPosts, sessions] = await Promise.all([
        api(`/api/learning/groups/${group.id}/members`),
        api(`/api/learning/groups/${group.id}/posts`),
        api(`/api/learning/groups/${group.id}/sessions`),
      ])
      setMembers(groupMembers)
      setPosts(groupPosts)
      setGroupSessions(sessions)
      setProgressValue(groupMembers.find((member) => member.user_id === user?.id)?.current_progress || 0)
    } catch (problem) {
      setPageError(problem.message)
    } finally {
      setBusy(false)
    }
  }

  async function joinGroup(group) {
    setBusy(true)
    setPageError('')
    try {
      const joined = await api(`/api/learning/groups/${group.id}/join`, { method: 'POST' })
      await loadGroups()
      setView('mine')
      await openGroup(joined)
    } catch (problem) {
      setPageError(problem.message)
    } finally {
      setBusy(false)
    }
  }

  async function createGroup(event) {
    event.preventDefault()
    setBusy(true)
    setPageError('')
    try {
      const created = await api('/api/learning/groups', { method: 'POST', body: { ...groupForm, skill_id: Number(groupForm.skill_id) } })
      setGroupForm({ skill_id: '', name: '', level: 'All levels', description: '' })
      await loadGroups()
      setView('mine')
      await openGroup(created)
    } catch (problem) {
      setPageError(problem.message)
    } finally {
      setBusy(false)
    }
  }

  async function leaveGroup() {
    if (!selectedGroup) return
    setBusy(true)
    setPageError('')
    try {
      await api(`/api/learning/groups/${selectedGroup.id}/leave`, { method: 'DELETE' })
      await loadGroups()
      setSelectedGroup(null)
      setView('mine')
    } catch (problem) {
      setPageError(problem.message)
    } finally {
      setBusy(false)
    }
  }

  async function updateProgress(event) {
    event.preventDefault()
    if (!selectedGroup) return
    setBusy(true)
    setPageError('')
    try {
      await api(`/api/learning/groups/${selectedGroup.id}/progress`, { method: 'PATCH', body: { current_progress: Number(progressValue) } })
      const updatedMembers = await api(`/api/learning/groups/${selectedGroup.id}/members`)
      setMembers(updatedMembers)
      const updated = updatedMembers.find((member) => member.user_id === user?.id)
      if (updated) setProgressValue(updated.current_progress)
      await loadGroups()
    } catch (problem) {
      setPageError(problem.message)
    } finally {
      setBusy(false)
    }
  }

  async function createPost(event) {
    event.preventDefault()
    const formElement = event.currentTarget
    const form = new FormData(formElement)
    const body = Object.fromEntries(form.entries())
    body.resource_url = body.resource_url || null
    setBusy(true)
    setPageError('')
    try {
      await api(`/api/learning/groups/${selectedGroup.id}/posts`, { method: 'POST', body })
      setPosts(await api(`/api/learning/groups/${selectedGroup.id}/posts`))
      formElement.reset()
    } catch (problem) {
      setPageError(problem.message)
    } finally {
      setBusy(false)
    }
  }

  async function reactToPost(post) {
    setBusy(true)
    setPageError('')
    try {
      const result = await api(`/api/learning/groups/posts/${post.id}/react`, { method: 'POST' })
      setReactedPosts((current) => ({ ...current, [post.id]: result.reacted }))
      setPosts((current) => current.map((item) => item.id === post.id ? { ...item, reaction_count: result.reaction_count } : item))
    } catch (problem) {
      setPageError(problem.message)
    } finally {
      setBusy(false)
    }
  }

  async function createGroupSession(event) {
    event.preventDefault()
    const formElement = event.currentTarget
    const form = new FormData(formElement)
    const body = Object.fromEntries(form.entries())
    body.meeting_link = body.meeting_link || null
    setBusy(true)
    setPageError('')
    try {
      await api(`/api/learning/groups/${selectedGroup.id}/sessions`, { method: 'POST', body })
      setGroupSessions(await api(`/api/learning/groups/${selectedGroup.id}/sessions`))
      formElement.reset()
    } catch (problem) {
      setPageError(problem.message)
    } finally {
      setBusy(false)
    }
  }

  const listedGroups = view === 'mine' ? myGroups : groups.filter((group) => !group.is_member)
  const ownProgress = members.find((member) => member.user_id === user?.id)?.current_progress ?? progressValue

  return <>
    <PageIntro eyebrow="LEARN ALONGSIDE EACH OTHER" title={<>A skill grows faster<br /><em>in good company.</em></>} text="Find a learning circle, share what you discover, and keep your progress moving together." />
    {pageError && <div className="alert alert-error group-alert" role="alert"><CircleHelp size={16} />{pageError}<button onClick={() => setPageError('')} aria-label="Dismiss"><X size={15} /></button></div>}
    {selectedGroup ? <>
      <button className="group-back" onClick={() => { setSelectedGroup(null); setPageError('') }}><ArrowDownLeft size={15} /> Back to groups</button>
      <div className="group-detail-heading"><div><span className="section-index">{selectedGroup.skill_name} · {selectedGroup.level}</span><h2>{selectedGroup.name}</h2><p>{selectedGroup.description || 'A shared space to practice, compare notes, and keep learning.'}</p></div><button className="button button-outline" disabled={busy} onClick={leaveGroup}>Leave group</button></div>
      <div className="group-detail-grid">
        <section className="panel group-members-panel"><div className="panel-heading"><div><span className="section-index">THE LEARNING CIRCLE</span><h3>Members <span className="group-member-count">{members.length}</span></h3></div><Users size={18} /></div>
          <form className="group-progress-form" onSubmit={updateProgress}><div><label htmlFor="group-progress">Your progress</label><strong>{ownProgress}%</strong></div><input id="group-progress" type="range" min="0" max="100" value={progressValue} onChange={(event) => setProgressValue(event.target.value)} /><button className="button button-small button-outline" disabled={busy}>Update progress</button></form>
          <div className="group-member-list">{members.map((member) => <article className="group-member" key={member.user_id}><span className="avatar avatar-medium mint">{initials(member.name)}</span><div className="group-member-info"><div><strong>{member.name}</strong><span>{member.current_progress}%</span></div>{member.bio && <p>{member.bio}</p>}<div className="goal-progress-track"><span style={{ width: `${member.current_progress}%` }} /></div></div></article>)}{!members.length && <p className="quiet-empty">Member details are loading.</p>}</div>
        </section>
        <section className="panel group-sessions-panel"><div className="panel-heading"><div><span className="section-index">MAKE TIME TO PRACTICE</span><h3>Upcoming sessions</h3></div><CalendarDays size={18} /></div>
          <div className="group-session-list">{groupSessions.filter((session) => session.status === 'scheduled').map((session) => <article className="group-session" key={session.id}><div className="group-session-date"><span>{new Date(`${session.date}T12:00:00`).toLocaleDateString('en', { month: 'short' }).toUpperCase()}</span><strong>{new Date(`${session.date}T12:00:00`).getDate()}</strong></div><div><strong>{session.title}</strong><p>{session.start_time?.slice(0, 5)}–{session.end_time?.slice(0, 5)} · Hosted by {session.host_name}</p>{session.meeting_link && <a href={session.meeting_link} target="_blank" rel="noreferrer">Open meeting link <ArrowRight size={13} /></a>}</div></article>)}{!groupSessions.some((session) => session.status === 'scheduled') && <p className="quiet-empty">No upcoming group sessions. Add one below when your group is ready to meet.</p>}</div>
          <form className="group-session-form" onSubmit={createGroupSession}><span className="section-index">SCHEDULE A GROUP SESSION</span><label className="field-label">Title<input name="title" required minLength="3" maxLength="180" placeholder="e.g. Practice together" /></label><label className="field-label">Date<input name="session_date" type="date" required min={new Date().toISOString().slice(0, 10)} /></label><div className="form-pair"><label className="field-label">Starts<input name="start_time" type="time" required /></label><label className="field-label">Ends<input name="end_time" type="time" required /></label></div><label className="field-label">Meeting link<input name="meeting_link" type="url" placeholder="https://…" /></label><button className="button button-dark" disabled={busy}>Schedule session <CalendarDays size={15} /></button></form>
        </section>
      </div>
      <section className="panel group-posts-panel"><div className="panel-heading"><div><span className="section-index">SHARE WHAT YOU LEARN</span><h3>Group posts</h3></div><MessageCircle size={18} /></div>
        <form className="group-post-form" onSubmit={createPost}><div className="form-pair"><label className="field-label">Post type<select name="post_type"><option value="experience">Experience</option><option value="tip">Tip</option><option value="resource">Resource</option><option value="problem">Problem</option><option value="solution">Solution</option></select></label><label className="field-label">Title<input name="title" required minLength="3" maxLength="180" placeholder="What did you discover?" /></label></div><label className="field-label">Your post<textarea name="content" required minLength="2" maxLength="5000" rows="3" placeholder="Share an experience, question, or useful insight with the group." /></label><label className="field-label">Resource link <span className="optional-label">optional</span><input name="resource_url" type="url" maxLength="2048" placeholder="https://…" /></label><button className="button button-dark" disabled={busy}>Share with group <Plus size={15} /></button></form>
        <div className="group-post-list">{posts.map((post) => <article className="group-post" key={post.id}><div className="group-post-top"><span className={`post-type-label ${post.post_type}`}>{post.post_type}</span><span>{post.author} · {new Date(post.created_at).toLocaleDateString([], { month: 'short', day: 'numeric' })}</span></div><h4>{post.title}</h4><p>{post.content}</p>{post.resource_url && <a className="group-resource-link" href={post.resource_url} target="_blank" rel="noreferrer">Open shared resource <ArrowRight size={14} /></a>}<button className={`group-react ${reactedPosts[post.id] ? 'reacted' : ''}`} onClick={() => reactToPost(post)} disabled={busy}><Star size={14} /> {reactedPosts[post.id] ? 'Appreciated' : 'Appreciate'} · {post.reaction_count}</button></article>)}{!posts.length && <p className="quiet-empty">Nothing shared yet. Start the group’s first conversation.</p>}</div>
      </section>
    </> : <>
      <section className="panel group-create-panel"><div className="panel-heading"><div><span className="section-index">START A LEARNING CIRCLE</span><h3>Create a group</h3></div><span className="edit-mark"><Plus size={17} /></span></div>
        <form className="group-create-form" onSubmit={createGroup}><label className="field-label">Skill<select required value={groupForm.skill_id} onChange={(event) => setGroupForm({ ...groupForm, skill_id: event.target.value })}><option value="">Choose the group skill</option>{skills.map((skill) => <option key={skill.id} value={skill.id}>{skill.name}</option>)}</select></label><label className="field-label">Group name<input required minLength="3" maxLength="160" value={groupForm.name} onChange={(event) => setGroupForm({ ...groupForm, name: event.target.value })} placeholder="e.g. Weekend watercolor practice" /></label><label className="field-label">Level<input maxLength="50" value={groupForm.level} onChange={(event) => setGroupForm({ ...groupForm, level: event.target.value })} /></label><label className="field-label">Description<input maxLength="2000" value={groupForm.description} onChange={(event) => setGroupForm({ ...groupForm, description: event.target.value })} placeholder="What will the group explore?" /></label><button className="button button-dark" disabled={busy || !groupForm.skill_id}>Create group <Plus size={15} /></button></form>
      </section>
      <div className="section-heading group-list-heading"><div><span className="section-index">LEARN SIDE BY SIDE</span><h2>{view === 'mine' ? 'My groups' : 'Learning groups'}</h2></div><span className="section-aside">{view === 'mine' ? myGroups.length : listedGroups.length} groups</span></div>
      <div className="filter-row group-filter-row"><button className={`filter-tab ${view === 'available' ? 'selected' : ''}`} onClick={() => setView('available')}>Explore groups</button><button className={`filter-tab ${view === 'mine' ? 'selected' : ''}`} onClick={() => setView('mine')}>My groups <span className="filter-badge">{myGroups.length}</span></button></div>
      <section className="learning-group-grid">{listedGroups.map((group) => <article className="learning-group-card" key={group.id}><div className="learning-group-card-top"><span className="group-skill-tag"><BookOpen size={13} /> {group.skill_name}</span><span className="group-level-tag">{group.level}</span></div><h3>{group.name}</h3><p>{group.description || 'A shared space to practice, compare notes, and keep learning together.'}</p><div className="group-card-progress"><div><span>Group progress</span><strong>{group.progress}%</strong></div><div className="goal-progress-track"><span style={{ width: `${group.progress}%` }} /></div></div><div className="learning-group-card-bottom"><span><Users size={14} /> {group.member_count} members</span>{group.next_session && <span><CalendarDays size={13} /> {new Date(`${group.next_session.date}T12:00:00`).toLocaleDateString('en', { month: 'short', day: 'numeric' })}</span>}{view === 'mine' ? <button className="button button-small" disabled={busy} onClick={() => openGroup(group)}>Open group <ArrowRight size={14} /></button> : <button className="button button-small button-dark" disabled={busy} onClick={() => joinGroup(group)}>Join group <Plus size={14} /></button>}</div></article>)}{!listedGroups.length && <EmptyState icon={Users} title={view === 'mine' ? 'Your group story starts here' : 'No open groups just yet'} body={view === 'mine' ? 'Join a learning group or create one above to get started.' : 'Try creating a group above, or check back as new learning circles form.'} />}</section>
    </>}
  </>
}

function ProgressMetric({ label, value, detail, tone }) {
  return <div className="progress-metric"><span className={`stat-icon ${tone}`}><TrendingUp size={17} /></span><div><span className="stat-label">{label}</span><strong>{value}</strong><small>{detail}</small></div></div>
}

function SkillColumn({ title, subtitle, tone, items, skills, form, setForm, onSubmit, onRemove, categories, busy }) {
  const chosen = new Set(items.map((item) => item.id))
  const [skillSearch, setSkillSearch] = useState('')
  const availableSkills = skills.filter((skill) => skill.name.toLowerCase().includes(skillSearch.toLowerCase()))
  return <section className={`skill-column ${tone}`}><div className="skill-column-heading"><div className={`column-symbol ${tone}`}>{tone === 'teach' ? <ArrowUpRight size={19} /> : <ArrowDownLeft size={19} />}</div><div><h2>{title}</h2><p>{subtitle}</p></div><span className="skill-total">{items.length.toString().padStart(2, '0')}</span></div>
    <div className="skill-chip-list">{items.map((item) => <div className="skill-chip" key={item.link_id}><div><strong>{item.name}</strong><span>{item.category} · {item.proficiency_level}</span>{item.acquired_through_skillswap && <small className="acquired-skill-source">Acquired through SkillSwap</small>}</div><button className="chip-remove" title={`Remove ${item.name}`} onClick={() => onRemove(item.link_id)}><X size={15} /></button></div>)}
      {!items.length && <div className="empty-skill">{tone === 'teach' ? 'Your first skill is waiting to be shared.' : 'Follow a question and find your next skill.'}</div>}
    </div>
    <form className="add-skill-form" onSubmit={onSubmit}><label className="field-label">Search the catalog<input value={skillSearch} onChange={(event) => setSkillSearch(event.target.value)} placeholder="Search skills" /></label><label className="field-label">Choose a skill<select required value={form.skill_id} onChange={(event) => setForm({ ...form, skill_id: event.target.value })}><option value="">Browse the catalog</option>{categories.map((group) => <optgroup label={group} key={group}>{availableSkills.filter((skill) => skill.category === group).map((skill) => <option key={skill.id} value={skill.id}>{skill.name}</option>)}</optgroup>)}</select></label>
      <label className="field-label">{tone === 'teach' ? 'Your level' : 'Starting point'}<select value={form.proficiency_level} onChange={(event) => setForm({ ...form, proficiency_level: event.target.value })}><option>Beginner</option><option>Intermediate</option><option>Advanced</option><option>Expert</option></select></label>
      <button className="button button-outline" disabled={busy || !form.skill_id}><Plus size={16} /> {chosen.has(Number(form.skill_id)) ? 'Update skill level' : 'Add skill'}</button>
    </form>
  </section>
}

function ExchangesPage({ requests, sessions, currentUser, onChange, onSchedule, onSessionReschedule, onSessionCancel, onSessionComplete, onReview, busy }) {
  const [filter, setFilter] = useState('all')
  const filtered = requests.filter((request) => filter === 'all' || request.status === filter || (filter === 'incoming' && request.receiver_id === currentUser?.id && request.status === 'pending'))
  return <>
    <PageIntro eyebrow="LET THE EXCHANGE BEGIN" title={<>Good skills travel<br /><em>in both directions.</em></>} text="Make a plan, find a time, and turn an introduction into something useful." />
    <div className="filter-row">{[['all', 'All requests'], ['incoming', 'Needs your reply'], ['accepted', 'Accepted'], ['pending', 'Pending']].map(([value, label]) => <button key={value} className={`filter-tab ${filter === value ? 'selected' : ''}`} onClick={() => setFilter(value)}>{label}{value === 'incoming' && requests.filter((item) => item.receiver_id === currentUser?.id && item.status === 'pending').length > 0 && <span className="filter-badge">{requests.filter((item) => item.receiver_id === currentUser?.id && item.status === 'pending').length}</span>}</button>)}</div>
    <section className="request-list">{filtered.map((request) => <RequestRow key={request.id} request={request} sessions={sessions} currentUser={currentUser} onChange={onChange} onSchedule={onSchedule} onReview={onReview} busy={busy} />)}{!filtered.length && <EmptyState icon={Send} title="No exchanges in this view" body="When a good-fit member reaches out, you’ll find the details here." />}</section>
    <div className="section-heading"><div><span className="section-index">UPCOMING EXCHANGES</span><h2>Scheduled sessions</h2></div></div>
    <section className="request-list">{sessions.filter((session) => !['completed', 'cancelled'].includes(session.status)).map((session) => <article className="request-row" key={session.id}><div><strong>{session.topic || 'Skill exchange'} with {session.partner_name}</strong><p>{session.session_date} · {session.start_time?.slice(0,5)}–{session.end_time?.slice(0,5)} · {session.exchange_mode === 'in_person' ? 'In person' : 'Online'}</p><p>Skills: {session.skill_offered?.name || 'Skill'} for {session.skill_requested?.name || 'Skill'}</p>{session.location && <p>{session.location}</p>}{session.meeting_link && <a href={session.meeting_link} target="_blank" rel="noreferrer">Open meeting link</a>}<p className="completion-status">{session.my_completion_confirmed ? 'You confirmed completion.' : session.partner_completion_confirmed ? 'Your partner confirmed; please confirm to complete the exchange.' : 'Both students must confirm before exchanged skills are added.'}</p><p className="reminder-status">{session.email_reminder_enabled ? `One-hour email reminder: ${session.reminder_status === 'sent' ? 'sent' : session.reminder_status === 'failed' ? 'will retry' : 'enabled'}.` : 'Email reminders are not enabled until SMTP is configured.'}</p></div><div className="goal-actions">{session.status !== 'completed' && <><button className="button button-small button-outline" onClick={() => onSessionReschedule(session)} disabled={busy}>Reschedule</button><button className="button button-small button-outline" onClick={() => onSessionCancel(session)} disabled={busy}>Cancel</button>{!session.my_completion_confirmed && <button className="button button-small" onClick={() => onSessionComplete(session)} disabled={busy}><Check size={14} /> Confirm completion</button>}</>}</div></article>)}</section>
    <div className="section-heading"><div><span className="section-index">EXCHANGES BOTH STUDENTS CONFIRMED</span><h2>Completed exchanges</h2></div></div>
    <section className="request-list">{sessions.filter((session) => session.status === 'completed').map((session) => <article className="request-row" key={session.id}><div><strong>{session.topic || 'Skill exchange'} with {session.partner_name}</strong><p>{session.skill_offered?.name || 'Skill'} for {session.skill_requested?.name || 'Skill'} · {session.session_date}</p><p>Your Skills I Can Teach list was updated where a skill was new.</p></div><span className="status-pill completed">Completed by both</span></article>)}{!sessions.some((session) => session.status === 'completed') && <p className="quiet-empty">Completed exchanges appear here after both students confirm.</p>}</section>
  </>
}

function RequestRow({ request, sessions = [], currentUser, onChange, onSchedule, onReview, compact = false, busy }) {
  const incoming = request.receiver_id === currentUser?.id
  const otherName = incoming ? request.sender_name : request.receiver_name
  const otherId = incoming ? request.sender_id : request.receiver_id
  const completedSession = sessions.find((session) =>
    session.status === 'completed' && session.exchange_request_id === request.id
    && (session.user_id === otherId || session.partner_user_id === otherId)
  )
  return <article className={`request-row ${compact ? 'compact' : ''}`}><span className={`avatar avatar-medium ${incoming ? 'peach' : 'mint'}`}>{initials(otherName)}</span><div className="request-person"><div className="request-title"><strong>{incoming ? request.sender_name : `You → ${request.receiver_name}`}</strong><span className={`status-pill ${request.status}`}>{request.status}</span></div><p>{incoming ? `${request.sender_name} wants to trade` : 'You proposed an exchange'} <b>{request.skill_offered?.name || 'a skill'}</b> for <b>{request.skill_requested?.name || 'a skill'}</b>.</p>{request.message && !compact && <blockquote>“{request.message}”</blockquote>}</div>
    {!compact && <div className="request-actions">{request.status === 'pending' && incoming && <><button className="button button-small button-dark" disabled={busy} onClick={() => onChange(request.id, 'accepted')}><Check size={14} /> Accept</button><button className="button button-small button-quiet" disabled={busy} onClick={() => onChange(request.id, 'declined')}>Reject</button></>}{request.status === 'pending' && !incoming && <button className="button button-small button-quiet" disabled={busy} onClick={() => onChange(request.id, 'cancelled')}>Cancel</button>}{request.status === 'accepted' && <button className="button button-small" onClick={() => onSchedule(request)}><CalendarDays size={14} /> Find a time</button>}{request.status === 'completed' && completedSession && <button className="button button-small" disabled={busy} onClick={() => onReview(completedSession)}><Star size={14} /> Leave a review</button>}</div>}
  </article>
}

function SessionsPage({ sessions, onComplete, onReview, busy }) {
  const [filter, setFilter] = useState('upcoming')
  const filtered = sessions.filter((session) => filter === 'all' || (filter === 'upcoming' ? session.status === 'scheduled' : session.status === 'completed'))
  return <>
    <PageIntro eyebrow="TIME WELL SPENT" title={<>A calendar for<br /><em>what you'll become.</em></>} text="Keep your skill exchanges intentional. Small sessions add up to real progress." />
    <div className="filter-row">{[['upcoming', 'Upcoming'], ['completed', 'Completed'], ['all', 'Everything']].map(([value, label]) => <button key={value} className={`filter-tab ${filter === value ? 'selected' : ''}`} onClick={() => setFilter(value)}>{label}</button>)}</div>
    <div className="session-list">{filtered.map((session) => <article className="session-card" key={session.id}><div className="session-date-block"><span>{session.session_date ? new Date(`${session.session_date}T12:00:00`).toLocaleDateString('en', { month: 'short' }).toUpperCase() : 'TBD'}</span><strong>{session.session_date ? new Date(`${session.session_date}T12:00:00`).getDate() : '—'}</strong><small>{session.session_date ? new Date(`${session.session_date}T12:00:00`).toLocaleDateString('en', { weekday: 'short' }).toUpperCase() : ''}</small></div><div className="session-details"><span className="section-index">SKILL EXCHANGE · {session.status.toUpperCase()}</span><h3>Time with {session.partner_name}</h3><p>{session.start_time?.slice(0, 5)} – {session.end_time?.slice(0, 5)}{session.notes ? ` · ${session.notes}` : ''}</p>{session.meeting_link && <a href={session.meeting_link} target="_blank" rel="noreferrer" className="meeting-link">Open meeting link <ArrowRight size={14} /></a>}</div><div className="session-actions">{session.status === 'scheduled' ? <button className="button button-small" disabled={busy} onClick={() => onComplete(session)}><Check size={14} /> Mark complete</button> : <button className="icon-button" title="Leave a review" onClick={() => onReview(session)}><Star size={16} /></button>}</div></article>)}{!filtered.length && <EmptyState icon={CalendarDays} title="A little space on your calendar" body="Accepted exchanges become sessions. Set a time together and make the first one count." />}</div>
  </>
}

function MessagesPage({ conversations, activeConversation, activeId, thread, currentUser, onSelect, onSend, busy }) {
  return <>
    <PageIntro eyebrow="A GOOD EXCHANGE STARTS WITH A CONVERSATION" title={<>Ideas are better<br /><em>when they're shared.</em></>} text="Coordinate the details, trade questions, and make the most of what you’re learning together." />
    <section className="conversation-shell">
      <aside className="conversation-list"><div className="conversation-list-heading"><span className="section-index">YOUR PEOPLE</span><strong>{conversations.length.toString().padStart(2, '0')}</strong></div>
        {conversations.map((conversation) => <button key={conversation.user.id} className={`conversation-link ${activeId === conversation.user.id ? 'selected' : ''}`} onClick={() => onSelect(conversation.user.id)}><span className="avatar avatar-medium mint">{initials(conversation.user.name)}</span><span className="conversation-copy"><strong>{conversation.user.name}</strong><small>{conversation.last_message || 'Your exchange is accepted. Say hello.'}</small></span>{conversation.unread_count > 0 && <span className="conversation-unread">{conversation.unread_count}</span>}</button>)}
        {!conversations.length && <div className="conversation-empty"><MessageCircle size={19} /><p>Accepted exchanges will become conversations here.</p></div>}
      </aside>
      <div className="thread-panel">
        {activeConversation ? <>
          <header className="thread-header"><span className="avatar avatar-medium peach">{initials(activeConversation.user.name)}</span><div><strong>{activeConversation.user.name}</strong><small>Skill exchange partner</small></div><span className="thread-online"><i /> CONNECTED</span></header>
          <div className="thread-messages">{thread.length ? thread.map((message) => <div className={`message-line ${message.sender_id === currentUser?.id ? 'outgoing' : 'incoming'}`} key={message.id}><div className="message-bubble">{message.content}<small>{new Date(message.created_at).toLocaleString([], { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' })}</small></div></div>) : <div className="thread-empty"><span className="empty-icon"><Sparkles size={19} /></span><strong>Every great exchange starts somewhere.</strong><p>Send {activeConversation.user.name.split(' ')[0]} a note to get the conversation moving.</p></div>}</div>
          <form className="message-composer" onSubmit={onSend}><input name="content" aria-label="Write a message" maxLength="5000" placeholder="Write a thoughtful note…" required /><button className="button button-dark" disabled={busy} title="Send message"><Send size={16} /><span>Send</span></button></form>
        </> : <div className="thread-prompt"><span className="prompt-symbol"><ArrowUpRight size={24} /></span><span className="section-index">MAKE THE FIRST MOVE</span><h3>Find your thread.</h3><p>Choose an accepted exchange to plan the details, share questions, and keep learning together.</p></div>}
      </div>
    </section>
  </>
}

function LeaderboardPage() {
  const [data, setData] = useState(null)
  const [error, setError] = useState('')
  useEffect(() => {
    api('/api/learning/leaderboard').then(setData).catch((problem) => setError(problem.message))
  }, [])
  return <>
    <PageIntro eyebrow="COMMUNITY ACHIEVEMENTS" title={<>Learning in good<br /><em>company.</em></>} text="Rankings are calculated from verified platform activity; no sample entries are used." />
    {error && <div className="alert alert-error" role="alert">{error}</div>}
    {data?.current_user && <div className="panel"><strong>Your rank: #{data.current_user.rank}</strong><span> · {data.current_user.points} points</span></div>}
    <div className="panel"><div className="panel-heading"><div><span className="section-index">OVERALL</span><h3>Leaderboard</h3></div><Trophy size={18} /></div>
      {(data?.leaderboard || []).map((row) => <article className="goal-row" key={row.user_id}><strong>#{row.rank}</strong><div><h4>{row.name}</h4><p>{row.points} points · {row.achievements} achievements</p></div></article>)}
      {!data?.leaderboard?.length && <p className="quiet-empty">No ranked activity yet.</p>}
    </div>
  </>
}

function BadgesPage() {
  const [data, setData] = useState(null)
  const [error, setError] = useState('')
  useEffect(() => {
    api('/api/learning/me/achievements').then(setData).catch((problem) => setError(problem.message))
  }, [])
  return <>
    <PageIntro eyebrow="YOUR ACHIEVEMENTS" title={<>Milestones earned<br /><em>along the way.</em></>} text="Badges are awarded automatically from completed, verified learning activity." />
    {error && <div className="alert alert-error" role="alert">{error}</div>}
    <div className="panel"><strong>{data?.total_xp || 0} total XP</strong></div>
    {data?.course_xp?.length > 0 && <div className="panel"><div className="panel-heading"><h3>Activity history</h3></div>{data.course_xp.map((item) => <article className="goal-row" key={item.skill_id}><div><strong>{item.skill_name}</strong><p>{item.xp} XP</p></div></article>)}</div>}
    <div className="badge-grid">{(data?.badge_progress || []).map((badge) => <article className={`badge-card ${badge.earned ? 'earned' : ''}`} key={badge.code}><Award size={20} /><h3>{badge.name}</h3><p>{badge.earned ? 'Earned' : `${badge.progress} / ${badge.target}`}</p></article>)}</div>
  </>
}

function ResourcesPage({ skills, currentUser }) {
  const [resources, setResources] = useState([])
  const [skillFilter, setSkillFilter] = useState('')
  const [editing, setEditing] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  async function load() {
    try {
      const path = skillFilter ? `/api/resources?skill_id=${Number(skillFilter)}` : '/api/resources'
      setResources(await api(path))
    } catch (problem) { setError(problem.message) }
  }
  useEffect(() => { load() }, [skillFilter])
  async function createResource(event) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const body = Object.fromEntries(form.entries())
    body.skill_id = body.skill_id ? Number(body.skill_id) : null
    body.group_id = null
    setBusy(true)
    setError('')
    try { await api('/api/resources', { method: 'POST', body }); event.currentTarget.reset(); await load() }
    catch (problem) { setError(problem.message) }
    finally { setBusy(false) }
  }
  async function updateResource(resourceId, event) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const body = Object.fromEntries(form.entries())
    setBusy(true)
    setError('')
    try {
      await api(`/api/resources/${resourceId}`, { method: 'PATCH', body })
      setEditing(null)
      await load()
    } catch (problem) { setError(problem.message) }
    finally { setBusy(false) }
  }
  async function deleteResource(resourceId) {
    setBusy(true)
    setError('')
    try {
      await api(`/api/resources/${resourceId}`, { method: 'DELETE' })
      await load()
    } catch (problem) { setError(problem.message) }
    finally { setBusy(false) }
  }
  return <>
    <PageIntro eyebrow="SHARED KNOWLEDGE" title={<>Useful resources,<br /><em>kept close.</em></>} text="Share documentation, tutorials, videos, notes, and references." />
    {error && <div className="alert alert-error" role="alert">{error}</div>}
    <form className="panel resource-form" onSubmit={createResource}>
      <div className="form-pair"><label className="field-label">Title<input name="title" required minLength="3" /></label><label className="field-label">Type<select name="resource_type"><option value="link">Link</option><option value="documentation">Documentation</option><option value="tutorial">Tutorial</option><option value="video">Video</option><option value="notes">Notes</option><option value="reference">Reference</option></select></label></div>
      <label className="field-label">URL<input name="url" type="url" required /></label>
      <div className="form-pair"><label className="field-label">Skill<select name="skill_id" defaultValue=""><option value="">Any skill</option>{skills.map((skill) => <option key={skill.id} value={skill.id}>{skill.name}</option>)}</select></label><label className="field-label">Description<textarea name="description" maxLength="3000" rows="3" /></label></div>
      <button className="button button-dark" disabled={busy}>Share resource <Plus size={15} /></button>
    </form>
    <label className="field-label">Filter by skill<select value={skillFilter} onChange={(event) => setSkillFilter(event.target.value)}><option value="">All skills</option>{skills.map((skill) => <option key={skill.id} value={skill.id}>{skill.name}</option>)}</select></label>
    <div className="resource-grid">{resources.map((resource) => <article className="panel resource-card" key={resource.id}>
      <span className="section-index">{resource.resource_type} · {resource.skill_name || 'General'}</span>
      {editing === resource.id ? <form onSubmit={(event) => updateResource(resource.id, event)}>
        <label className="field-label">Title<input name="title" defaultValue={resource.title} required minLength="3" /></label>
        <label className="field-label">Description<textarea name="description" defaultValue={resource.description || ''} maxLength="3000" /></label>
        <label className="field-label">URL<input name="url" type="url" defaultValue={resource.url} required /></label>
        <button className="button button-small" disabled={busy}>Save</button>
        <button type="button" className="button button-small button-outline" onClick={() => setEditing(null)}>Cancel</button>
      </form> : <>
        <h3>{resource.title}</h3><p>{resource.description}</p>
        <a href={resource.url} target="_blank" rel="noreferrer">Open resource <ArrowRight size={14} /></a>
        {resource.creator_id === currentUser?.id && <div className="goal-actions">
          <button type="button" className="button button-small button-outline" onClick={() => setEditing(resource.id)}>Edit</button>
          <button type="button" className="button button-small" onClick={() => deleteResource(resource.id)} disabled={busy}>Delete</button>
        </div>}
      </>}
    </article>)}</div>
    {!resources.length && <p className="quiet-empty">No shared resources yet.</p>}
  </>
}

function ProfilePage({ user, form, setForm, save, busy }) {
  const [availability, setAvailability] = useState([])
  const [availabilityBusy, setAvailabilityBusy] = useState(false)
  const [availabilityError, setAvailabilityError] = useState('')
  useEffect(() => {
    api('/api/learning/availability/me')
      .then(setAvailability)
      .catch((problem) => setAvailabilityError(problem.message))
  }, [])
  async function saveAvailability(event) {
    event.preventDefault()
    const data = new FormData(event.currentTarget)
    const slots = []
    for (const day of ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']) {
      const start = data.get(`${day}_start`)
      const end = data.get(`${day}_end`)
      if (start && end) slots.push({ day_of_week: day, start_time: start, end_time: end, timezone: data.get('timezone') || null })
    }
    setAvailabilityBusy(true)
    setAvailabilityError('')
    try {
      setAvailability(await api('/api/learning/availability/me', { method: 'PUT', body: { slots } }))
    } catch (problem) {
      setAvailabilityError(problem.message)
    } finally {
      setAvailabilityBusy(false)
    }
  }
  return <>
    <PageIntro eyebrow="A NOTE ABOUT YOU" title={<>Every good exchange<br /><em>starts with a hello.</em></>} text="Help other members know who they're learning with. A few honest details go a long way." />
    <div className="profile-layout"><section className="profile-card"><div className="profile-cover"><span className="cover-stamp">MEMBER<br />SINCE 2026</span></div><div className="profile-overview"><span className="avatar profile-avatar">{initials(user?.name)}</span><h2>{user?.name}</h2><span>{user?.location || 'Location not set'}</span><p>{user?.bio || 'A curious mind looking for the next thing to learn.'}</p><div className="profile-metrics"><div><strong>{user?.completed_sessions || 0}</strong><span>sessions</span></div><div><strong>{user?.rating ? Number(user.rating).toFixed(1) : '—'}</strong><span>member rating</span></div><div><strong>{user?.preferred_language || '—'}</strong><span>language</span></div></div></div></section>
      <form className="profile-form panel" onSubmit={save}><div className="panel-heading"><div><span className="section-index">YOUR MEMBER CARD</span><h3>Profile details</h3></div><span className="edit-mark"><Settings2 size={17} /></span></div>
        <label className="field-label">Name<input required value={form.name} onChange={(event) => setForm({ ...form, name: event.target.value })} /></label>
        <label className="field-label">Short introduction<textarea rows="4" maxLength="500" value={form.bio} onChange={(event) => setForm({ ...form, bio: event.target.value })} placeholder="What do you enjoy sharing? What are you curious about?" /></label>
        <div className="form-pair"><label className="field-label">Department<input value={form.department} onChange={(event) => setForm({ ...form, department: event.target.value })} placeholder="e.g. Computer Science" /></label><label className="field-label">Year of study<input value={form.year_of_study} onChange={(event) => setForm({ ...form, year_of_study: event.target.value })} placeholder="e.g. 2nd year" /></label></div>
        <div className="form-pair"><label className="field-label">Location or institution<input value={form.location} onChange={(event) => setForm({ ...form, location: event.target.value })} placeholder="City or institution" /></label><label className="field-label">Preferred communication<select value={form.preferred_communication} onChange={(event) => setForm({ ...form, preferred_communication: event.target.value })}><option value="">Choose</option><option value="Messages">Messages</option><option value="Video call">Video call</option><option value="In person">In person</option></select></label></div>
        <div className="form-pair"><label className="field-label">Preferred language<input value={form.preferred_language} onChange={(event) => setForm({ ...form, preferred_language: event.target.value })} placeholder="e.g. English" /></label><label className="field-label">Profile picture URL<input type="url" value={form.profile_picture} onChange={(event) => setForm({ ...form, profile_picture: event.target.value })} placeholder="https://…" /></label></div>
        <div className="profile-save"><span>Clear details help people find a suitable exchange.</span><button className="button button-dark" disabled={busy}>Save profile <ArrowRight size={15} /></button></div></form></div>
      {availabilityError && <div className="alert alert-error" role="alert">{availabilityError}</div>}
      <form className="profile-form panel" onSubmit={saveAvailability}>
        <div className="panel-heading"><div><span className="section-index">WHEN YOU'RE AVAILABLE</span><h3>Exchange availability</h3></div></div>
        <label className="field-label">Timezone<input name="timezone" defaultValue={availability[0]?.timezone || ''} placeholder="e.g. Asia/Kolkata" /></label>
        {['Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday'].map((day) => {
          const slot = availability.find((item) => item.day_of_week === day)
          return <div className="form-pair" key={day}><label className="field-label">{day} start<input type="time" name={`${day}_start`} defaultValue={slot?.start_time?.slice(0,5) || ''} /></label><label className="field-label">{day} end<input type="time" name={`${day}_end`} defaultValue={slot?.end_time?.slice(0,5) || ''} /></label></div>
        })}
        <div className="profile-save"><span>{availability.length ? `${availability.length} availability slot(s) saved.` : 'Add at least one time for exchange partners.'}</span><button className="button button-dark" disabled={availabilityBusy}>Save availability</button></div>
      </form>
  </>
}

function PageIntro({ eyebrow, title, text }) {
  return <section className="page-intro"><span className="eyebrow"><span /> {eyebrow}</span><h1>{title}</h1><p>{text}</p><div className="intro-rule" /></section>
}

function EmptyState({ icon: Icon, title, body }) {
  return <div className="empty-state"><span className="empty-icon"><Icon size={20} /></span><h3>{title}</h3><p>{body}</p></div>
}

function Modal({ modal, skills, close, schedule, assessment, review, busy, error }) {
  const title = modal.kind === 'schedule' ? 'Make a little time' : modal.kind === 'assessment' ? 'Capture the progress' : 'Leave something kind'
  const subtitle = modal.kind === 'schedule' ? `Set up your exchange with ${modal.request.receiver_name}.` : modal.kind === 'assessment' ? 'Before and after scores help recommendations learn what works.' : `How was your exchange with ${modal.session.partner_name}?`
  return <div className="modal-backdrop" onMouseDown={(event) => { if (event.target === event.currentTarget) close() }}><section className="modal"><div className="modal-top"><span className="modal-spark"><Sparkles size={18} /></span><button className="icon-button" onClick={close} title="Close"><X size={18} /></button></div><span className="section-index">A SMALL NEXT STEP</span><h2>{title}</h2><p className="modal-subtitle">{subtitle}</p>
    {modal.kind === 'schedule' && error && <div className="alert alert-error" role="alert"><CircleHelp size={16} />{error}</div>}
    {modal.kind === 'schedule' && <form onSubmit={schedule}><label className="field-label">Exchange topic<input name="topic" required maxLength="200" placeholder="What will you exchange?" /></label><label className="field-label">Date<input type="date" name="session_date" required min={new Date().toISOString().slice(0, 10)} /></label><div className="form-pair"><label className="field-label">Starts<input type="time" name="start_time" required /></label><label className="field-label">Ends<input type="time" name="end_time" required /></label></div><div className="form-pair"><label className="field-label">Mode<select name="exchange_mode"><option value="online">Online</option><option value="in_person">In person</option></select></label><label className="field-label">Location or meeting link<input name="location" maxLength="1000" placeholder="Library, café, or meeting room" /></label></div><label className="field-label">Meeting link<input type="url" name="meeting_link" placeholder="https://…" /></label><label className="field-label">A note for your partner<textarea name="notes" rows="2" placeholder="What would make this exchange useful?" /></label><button className="button button-dark modal-submit" disabled={busy}>Book the session <ArrowRight size={15} /></button></form>}
    {modal.kind === 'assessment' && <form onSubmit={assessment}><label className="field-label">Skill practiced<select name="skill_id" required defaultValue=""><option value="" disabled>Choose a skill</option>{skills.map((skill) => <option key={skill.id} value={skill.id}>{skill.name}</option>)}</select></label><div className="form-pair"><label className="field-label">Before (0–100)<input name="before_score" type="number" min="0" max="100" defaultValue="30" required /></label><label className="field-label">After (0–100)<input name="after_score" type="number" min="0" max="100" defaultValue="45" required /></label></div><label className="check-label"><input type="checkbox" name="goal_achieved" /> I reached the goal I set for this session</label><button className="button button-dark modal-submit" disabled={busy}>Record the outcome <ArrowRight size={15} /></button></form>}
    {modal.kind === 'review' && <form onSubmit={review}><div className="rating-fields">{[['communication', 'Communication'], ['teaching_quality', 'Teaching quality'], ['helpfulness', 'Helpfulness']].map(([name, label]) => <label className="field-label" key={name}>{label}<select name={name} defaultValue="5">{[5, 4, 3, 2, 1].map((rating) => <option value={rating} key={rating}>{rating} / 5</option>)}</select></label>)}</div><label className="field-label">A note for them<textarea name="feedback" rows="3" maxLength="2000" placeholder="What made the exchange worthwhile?" /></label><button className="button button-dark modal-submit" disabled={busy}>Share feedback <ArrowRight size={15} /></button></form>}
  </section></div>
}

export default App