@{
    # Fail the build on errors and warnings; informational rules are reported only.
    Severity     = @('Error', 'Warning')
    ExcludeRules = @(
        # Scripts print a result table for the operator on purpose.
        'PSAvoidUsingWriteHost'
    )
}
