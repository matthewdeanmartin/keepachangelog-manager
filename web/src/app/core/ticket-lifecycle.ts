import type { TaskFragment } from './models';

export const priorities = ['urgent', 'high', 'normal', 'low'];
export function priorityOf(ticket: TaskFragment) {
  return ticket.custom['Priority']?.trim().toLowerCase() || 'normal';
}
export const closed = (status: string) => status === 'done' || status === 'wontfix';
export function inScope(ticket: TaskFragment, scope: string) {
  const archived = !!ticket.custom['KATL-Archived'];
  switch (scope) {
    case 'archived':
      return archived;
    case 'closed':
      return closed(ticket.status);
    case 'open':
      return !archived && !closed(ticket.status);
    case 'all':
      return true;
    default:
      return !archived;
  }
}
export function age(ticket: TaskFragment, now = Date.now()) {
  const days = Math.floor((now - Date.parse(ticket.custom['Created'])) / 86400000);
  return !Number.isFinite(days) || days < 0 ? 'Age unknown' : days === 0 ? 'Today' : days + 'd old';
}

export function lifecycle(
  before: TaskFragment | undefined,
  ticket: TaskFragment,
  now = new Date().toISOString(),
): TaskFragment {
  const custom = { ...ticket.custom };
  const previous = before?.custom;
  const wasArchived = !!previous?.['KATL-Archived'];
  let event = '';
  if (!before) {
    custom['Created'] ||= now.slice(0, 10);
    event = 'created ' + ticket.status;
  } else if (!closed(ticket.status) && (closed(before.status) || wasArchived)) {
    delete custom['KATL-Archived'];
    event = 'reopen ' + before.status + ' → ' + ticket.status;
  } else if (custom['KATL-Archived'] && !wasArchived && closed(ticket.status)) {
    custom['KATL-Archived'] = now;
    event = 'archived ' + ticket.status;
  } else if (before.status !== ticket.status) {
    event = 'status ' + before.status + ' → ' + ticket.status;
  }
  if (event)
    custom['KATL-History'] = [previous?.['KATL-History'], now + ' ' + event]
      .filter(Boolean)
      .join(' | ');
  return { ...ticket, custom };
}
