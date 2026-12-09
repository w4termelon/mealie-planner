import { BaseAPI } from "../base/base-clients";
import { route } from "../base/route";
import type { QueryValue } from "../base/route";
import type {
  PlanDayOut,
  PlanDayPatch,
  PlanGenerateRequest,
  PlanRange,
  PlannerAttendanceExceptionCreate,
  PlannerAttendanceExceptionOut,
  PlannerAttendancePatternCreate,
  PlannerAttendancePatternOut,
  PlannerConvenienceAdjust,
  PlannerConvenienceItemCreate,
  PlannerConvenienceItemOut,
  PlannerDayOverrideCreate,
  PlannerDayOverrideOut,
  PlannerEatOutRuleCreate,
  PlannerEatOutRuleOut,
  PlannerFilters,
  PlannerHouseholdSettingsCreate,
  PlannerHouseholdSettingsOut,
  PlannerMemberCreate,
  PlannerMemberDetail,
  PlannerMemberOut,
  PlannerMoodPeriodCreate,
  PlannerMoodPeriodOut,
  PlannerPreferenceItem,
  PlannerRecipeProfileCreate,
  PlannerRecipeProfileOut,
  PlannerTagDimensionCreate,
  PlannerTagDimensionOut,
  RecipeSummary,
} from "../types/smart-planner";

const household = "/api/households/smart-planner";
const group = "/api/groups/smart-planner";

/** Drops empty filter values so the query string only carries active filters. */
function filterParams(filters: PlannerFilters = {}): Record<string, QueryValue> {
  const params: Record<string, QueryValue> = {};
  for (const [key, value] of Object.entries(filters)) {
    if (Array.isArray(value) ? value.length : value) {
      params[key] = value as QueryValue;
    }
  }
  return params;
}

export class SmartPlannerApi extends BaseAPI {
  // plan
  getPlan(from: string, to: string) {
    return this.requests.get<PlanDayOut[]>(route(`${household}/plan`, { from, to }));
  }

  generate(body: PlanGenerateRequest) {
    return this.requests.post<PlanDayOut[]>(`${household}/plan/generate`, body);
  }

  shuffle(body: PlanRange) {
    return this.requests.post<PlanDayOut[]>(`${household}/plan/shuffle`, body);
  }

  patchDay(date: string, body: PlanDayPatch) {
    return this.requests.patch<PlanDayOut, PlanDayPatch>(`${household}/plan/${date}`, body);
  }

  suggestions(date: string, filters: PlannerFilters = {}, limit = 20) {
    return this.requests.get<RecipeSummary[]>(
      route(`${household}/plan/${date}/suggestions`, { ...filterParams(filters), limit }),
    );
  }

  searchRecipes(filters: PlannerFilters = {}) {
    return this.requests.get<RecipeSummary[]>(route(`${household}/recipes/search`, filterParams(filters)));
  }

  // settings
  getSettings() {
    return this.requests.get<PlannerHouseholdSettingsOut>(`${household}/settings`);
  }

  putSettings(body: PlannerHouseholdSettingsCreate) {
    return this.requests.put<PlannerHouseholdSettingsOut, PlannerHouseholdSettingsCreate>(`${household}/settings`, body);
  }

  // members
  getMembers() {
    return this.requests.get<PlannerMemberDetail[]>(`${household}/members`);
  }

  getMember(id: string) {
    return this.requests.get<PlannerMemberDetail>(`${household}/members/${id}`);
  }

  createMember(body: PlannerMemberCreate) {
    return this.requests.post<PlannerMemberDetail>(`${household}/members`, body);
  }

  updateMember(id: string, body: PlannerMemberCreate) {
    return this.requests.put<PlannerMemberDetail, PlannerMemberCreate>(`${household}/members/${id}`, body);
  }

  deleteMember(id: string) {
    return this.requests.delete<PlannerMemberOut>(`${household}/members/${id}`);
  }

  putMemberPreferences(id: string, body: PlannerPreferenceItem[]) {
    return this.requests.put<PlannerMemberDetail, PlannerPreferenceItem[]>(`${household}/members/${id}/preferences`, body);
  }

  // attendance
  getAttendancePattern() {
    return this.requests.get<PlannerAttendancePatternOut[]>(`${household}/attendance/pattern`);
  }

  putAttendancePattern(body: PlannerAttendancePatternCreate[]) {
    return this.requests.put<PlannerAttendancePatternOut[], PlannerAttendancePatternCreate[]>(
      `${household}/attendance/pattern`,
      body,
    );
  }

  getAttendanceExceptions() {
    return this.requests.get<PlannerAttendanceExceptionOut[]>(`${household}/attendance/exceptions`);
  }

  createAttendanceException(body: PlannerAttendanceExceptionCreate) {
    return this.requests.post<PlannerAttendanceExceptionOut>(`${household}/attendance/exceptions`, body);
  }

  updateAttendanceException(id: string, body: PlannerAttendanceExceptionCreate) {
    return this.requests.put<PlannerAttendanceExceptionOut, PlannerAttendanceExceptionCreate>(
      `${household}/attendance/exceptions/${id}`,
      body,
    );
  }

  deleteAttendanceException(id: string) {
    return this.requests.delete<PlannerAttendanceExceptionOut>(`${household}/attendance/exceptions/${id}`);
  }

  // eat-out rules
  getRules() {
    return this.requests.get<PlannerEatOutRuleOut[]>(`${household}/rules`);
  }

  createRule(body: PlannerEatOutRuleCreate) {
    return this.requests.post<PlannerEatOutRuleOut>(`${household}/rules`, body);
  }

  updateRule(id: string, body: PlannerEatOutRuleCreate) {
    return this.requests.put<PlannerEatOutRuleOut, PlannerEatOutRuleCreate>(`${household}/rules/${id}`, body);
  }

  deleteRule(id: string) {
    return this.requests.delete<PlannerEatOutRuleOut>(`${household}/rules/${id}`);
  }

  previewRule(id: string, count = 5, from?: string) {
    return this.requests.get<string[]>(route(`${household}/rules/${id}/preview`, from ? { count, from } : { count }));
  }

  // day overrides
  getOverrides() {
    return this.requests.get<PlannerDayOverrideOut[]>(`${household}/overrides`);
  }

  createOverride(body: PlannerDayOverrideCreate) {
    return this.requests.post<PlannerDayOverrideOut>(`${household}/overrides`, body);
  }

  deleteOverride(date: string) {
    return this.requests.delete<PlannerDayOverrideOut>(`${household}/overrides/${date}`);
  }

  // moods
  getMoods() {
    return this.requests.get<PlannerMoodPeriodOut[]>(`${household}/moods`);
  }

  createMood(body: PlannerMoodPeriodCreate) {
    return this.requests.post<PlannerMoodPeriodOut>(`${household}/moods`, body);
  }

  updateMood(id: string, body: PlannerMoodPeriodCreate) {
    return this.requests.put<PlannerMoodPeriodOut, PlannerMoodPeriodCreate>(`${household}/moods/${id}`, body);
  }

  deleteMood(id: string) {
    return this.requests.delete<PlannerMoodPeriodOut>(`${household}/moods/${id}`);
  }

  // convenience stock
  getConvenience() {
    return this.requests.get<PlannerConvenienceItemOut[]>(`${household}/convenience`);
  }

  createConvenience(body: PlannerConvenienceItemCreate) {
    return this.requests.post<PlannerConvenienceItemOut>(`${household}/convenience`, body);
  }

  updateConvenience(id: string, body: PlannerConvenienceItemCreate) {
    return this.requests.put<PlannerConvenienceItemOut, PlannerConvenienceItemCreate>(`${household}/convenience/${id}`, body);
  }

  deleteConvenience(id: string) {
    return this.requests.delete<PlannerConvenienceItemOut>(`${household}/convenience/${id}`);
  }

  adjustConvenience(id: string, body: PlannerConvenienceAdjust) {
    return this.requests.post<PlannerConvenienceItemOut>(`${household}/convenience/${id}/adjust`, body);
  }

  // group level
  getTagDimensions() {
    return this.requests.get<PlannerTagDimensionOut[]>(`${group}/tag-dimensions`);
  }

  putTagDimensions(body: PlannerTagDimensionCreate[]) {
    return this.requests.put<PlannerTagDimensionOut[], PlannerTagDimensionCreate[]>(`${group}/tag-dimensions`, body);
  }

  getRecipeProfiles() {
    return this.requests.get<PlannerRecipeProfileOut[]>(`${group}/recipe-profiles`);
  }

  putRecipeProfiles(body: PlannerRecipeProfileCreate[]) {
    return this.requests.put<PlannerRecipeProfileOut[], PlannerRecipeProfileCreate[]>(`${group}/recipe-profiles`, body);
  }
}
