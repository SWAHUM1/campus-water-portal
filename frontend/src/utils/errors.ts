import axios from "axios";

import type { ApiErrorBody } from "../types/api";

export function isNetworkError(error: unknown): boolean {
  return axios.isAxiosError(error) && !error.response;
}

export function getErrorMessage(error: unknown): string {
  if (axios.isAxiosError<ApiErrorBody>(error)) {
    if (error.response?.status === 401) {
      return "Your session has expired. Please log in again.";
    }
    if (error.response?.status === 403) {
      return (
        error.response.data?.error?.message ??
        "You do not have permission to perform this action."
      );
    }
    return (
      error.response?.data?.error?.message ??
      error.message ??
      "The request could not be completed."
    );
  }
  if (error instanceof Error) {
    return error.message;
  }
  return "Something went wrong. Please try again.";
}
