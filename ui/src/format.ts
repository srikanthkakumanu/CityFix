import type { IssueStatus, IssueType, Role } from './types';

/** Display helpers only. Scores are shown exactly as the API returned them. */

const TYPE_LABELS: Record<IssueType, string> = {
  pothole: 'Pothole',
  broken_streetlight: 'Broken streetlight',
  water_main_leak: 'Water main leak',
  graffiti: 'Graffiti',
  downed_tree: 'Downed tree',
};
export const ISSUE_TYPES = Object.keys(TYPE_LABELS) as IssueType[];

const STATUS_LABELS: Record<IssueStatus, string> = {
  open: 'Open',
  in_progress: 'In progress',
  resolved: 'Resolved',
};

export const ROLES: Role[] = ['resident', 'crew', 'admin'];

export const issueTypeLabel = (t: IssueType): string => TYPE_LABELS[t];
export const statusLabel = (s: IssueStatus): string => STATUS_LABELS[s];

export function formatScore(score: number): string {
  return score.toFixed(1);
}

export function formatDate(iso: string): string {
  const date = new Date(iso);
  return Number.isNaN(date.getTime()) ? iso : date.toLocaleString();
}

export function formatCoordinates(latitude: number, longitude: number): string {
  return `${latitude.toFixed(5)}, ${longitude.toFixed(5)}`;
}
