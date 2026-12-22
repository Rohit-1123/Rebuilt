"use client";

/** Shows a recovery code the one time it is available. */
export const SaveCode = ({ code }: { code: string }) => (
  <div className="mock" role="status">
    <p>Your recovery code: <code className="plate select-all">{code}</code></p>
    <p>Write it down and keep it safe. It is shown only now, and it is the only way back in if you forget your password.
      It works once.</p>
  </div>
);
