import type { InputHTMLAttributes, ReactNode } from 'react'

interface AuthFieldProps
  extends Omit<
    InputHTMLAttributes<HTMLInputElement>,
    'id' | 'value' | 'onChange' | 'type' | 'className'
  > {
  id: string
  label: string
  value: string
  onChange: (value: string) => void
  error?: string
  type?: InputHTMLAttributes<HTMLInputElement>['type']
  className?: string
  trailing?: ReactNode
}

export function AuthField({
  id,
  label,
  value,
  onChange,
  error,
  type = 'text',
  trailing,
  className,
  ...inputProps
}: AuthFieldProps) {
  const errorId = `${id}-error`

  return (
    <div className="auth-field">
      <label className="auth-label" htmlFor={id}>
        <span className="auth-label-dot" aria-hidden="true" />
        {label}
      </label>
      <div className="auth-input-wrap">
        <input
          {...inputProps}
          id={id}
          name={id}
          type={type}
          value={value}
          onChange={(event) => onChange(event.target.value)}
          aria-invalid={error ? true : undefined}
          aria-describedby={error ? errorId : undefined}
          className={`auth-input${type === 'password' ? ' auth-password-input' : ''}${
            className ? ` ${className}` : ''
          }`}
        />
        {trailing}
      </div>
      {error && (
        <p className="auth-error" id={errorId} role="alert">
          {error}
        </p>
      )}
    </div>
  )
}