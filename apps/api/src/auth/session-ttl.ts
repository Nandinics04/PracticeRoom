/** Absolute auth cookie / DB session lifetime. Override with PRACTICE_ROOM_AUTH_HOURS. */
export function authSessionMs(): number {
    const hours = Number(process.env.PRACTICE_ROOM_AUTH_HOURS);
    const safe = Number.isFinite(hours) && hours > 0 ? hours : 24 * 7;
    return Math.round(safe * 60 * 60 * 1000);
}

export function authSessionMaxAgeSeconds(): number {
    return Math.max(60, Math.floor(authSessionMs() / 1000));
}
