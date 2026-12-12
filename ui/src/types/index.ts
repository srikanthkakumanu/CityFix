import type { components } from './api';

// Types come from the backend's OpenAPI schema (npm run gen:api); nothing here is hand-written.
type Schemas = components['schemas'];
export type Issue = Schemas['IssueOut'];
export type User = Schemas['UserOut'];
export type SessionInfo = Schemas['SessionOut'];
export type Role = User['role'];
export type IssueType = Issue['issue_type'];
export type IssueStatus = Issue['status'];
export type ReportIssueRequest = Schemas['ReportIssueRequest'];
export type UiReport = Schemas['UiReport'];
