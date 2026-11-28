export function formatError(error: unknown): string {
  if (error instanceof Error && error.message) {
    return error.message;
  }
  if (typeof error === 'string' && error.length > 0) {
    return error;
  }
  if (error && typeof error === 'object' && 'message' in error) {
    const msg = (error as { message: unknown }).message;
    if (typeof msg === 'string' && msg.length > 0) {
      return msg;
    }
  }
  try {
    return String(error);
  } catch {
    return 'An unexpected error occurred.';
  }
}

export function isReactDispatcherError(error: unknown): boolean {
  const message = formatError(error).toLowerCase();
  return (
    message.includes('resolvedispatcher')
    || message.includes('invalid hook call')
    || (
      message.includes('dispatcher')
      && message.includes('usestate')
    )
  );
}
