import os, re, subprocess
from pathlib import Path


MISSING_TEXT={'file':lambda args:args[0]+' missing','not_file':lambda args:args[0]+' exists',
              'grep':lambda args:'pattern not found in '+args[1],'not_grep':lambda args:'pattern found in '+args[1]}


EXCERPT_LINES,EXCERPT_WIDTH,EXCERPT_TEXT=25,200,2500
FAILURE_LINE=re.compile(r'\s*(?:--- FAIL|(?:FAIL|ERROR): |E  |panic: |[\w.]*(?:Error|Exception)(?: \[|:|$)|.*panicked at)')


def run_check(check, quiet=False, cwd=None, timeout=None, index=None, grade=False, require_tests=False, census=None, output_digest=False):
    """Return normalized verification status separately from process status.

    grade adds what the check proved (validation_tier); require_tests fails a passing
    test command that ran no tests or whose summary could not be read."""
    from .processes import supervised_process
    from .validation import check_args
    from . import validation_tier
    check_args(check)
    capture=grade and validation_tier.argv_tier(check)==validation_tier.ASSERTIONS
    output=''
    truncated=False
    kind,*args=check
    result={'code':0,'command_exit_status':None,'signal':None,'error_type':None}
    if output_digest:
        result['output_digest'] = None
    limit=float(os.environ.get('VERIFY_TIMEOUT','60')) if timeout is None else float(timeout)
    try:
        if kind in ('file','not_file'):
            path=Path(cwd or Path.cwd())/args[0]
            if kind=='file':ok=path.exists()
            else:
                try:path.lstat()
                except (FileNotFoundError,NotADirectoryError):ok=True
                else:ok=False
            result['code']=int(not ok)
        else:
            # grep reads its standard input for '-'; here it names a file.
            if kind in ('grep','not_grep'):cmd=['grep','-q','--',*args[:-1],'./-' if args[-1]=='-' else args[-1]]
            elif kind=='exec':cmd=['bash','-o','pipefail','-c',args[0]]
            elif kind=='test':cmd=['test',*args]
            else:cmd=args
            if census is not None or capture or output_digest:
                status, output, truncated = run_captured(cmd, cwd, limit, with_limit=True,
                                                        metadata=result if output_digest else None)
            else:status=supervised_process(cmd,cwd,quiet,limit).returncode
            result['command_exit_status']=status
            result['code']=int(status!=0)
            if kind=='not_grep' and status in (0,1):result['code']=1-status
            if status<0:
                result['signal']=-status;result['error_type']='signal'
            elif kind in ('grep','not_grep','test') and status>1:
                result['code']=2;result['error_type']=kind+'_error'
    except subprocess.TimeoutExpired:
        result['code']=2;result['error_type']='timeout'
    except OSError as error:
        result['code']=2;result['error_type']=type(error).__name__
    explanation=None
    if census is not None:
        from .census import reconcile
        result['census']=reconcile(check,output,census,truncated)
        if result['code']==0 and not result['census']['satisfied']:
            result.update(code=1,error_type='test_census_mismatch')
            explanation='test census incomplete or unmet: '+str(result['census']['unmet'])
            if not result['census']['complete'] and '-m' in cmd and 'unittest' in cmd:
                explanation+='; a test that prints or logs splits its result line, which unittest -b prevents'
    if grade:
        result['grade']=validation_tier.grade(check,output,require_tests=require_tests)
        if require_tests and result['code']==0:
            explanation=validation_tier.shortfall(result['grade'])
            if explanation:
                result['code']=1;result['error_type']='tests_not_counted'
    details=[] if index is None else ['check '+str(index)]
    if grade and validation_tier.describe(result['grade']):details.append(validation_tier.describe(result['grade']))
    if result['code']==1 and kind in MISSING_TEXT:details.append(MISSING_TEXT[kind](args))
    if result['error_type']=='timeout':details.append(f'timeout after {limit:g}s')
    elif result['signal']:details.append('signal '+str(result['signal']))
    elif result['error_type'] and result['command_exit_status'] is None:details.append(result['error_type'])
    elif result['code'] and result['command_exit_status'] and not explanation:details.append('exit '+str(result['command_exit_status']))
    suffix=' ('+', '.join(details)+')' if details else ''
    print(('PASS' if result['code']==0 else 'FAIL')+': '+kind+suffix)
    if explanation:print('  '+explanation)
    excerpt=failure_excerpt(output) if result['code'] else ''
    if excerpt:print(excerpt)
    return result


def failure_excerpt(output):
    """The last failure of a test run, printed and never stored, so nobody has to run it again just to read it.

    Output that a program buffered can follow the failure; then the lines up to the failure are shown. The mark at each
    line keeps the text of a command apart from what the controller says."""
    lines=[''.join(char if char.isprintable() else ' ' for char in line.expandtabs(4)).rstrip()[:EXCERPT_WIDTH] for line in output.splitlines()]
    lines=[line for line in lines if line.strip('=-^~ ')]
    last=next((number for number in range(len(lines)-1,-1,-1) if FAILURE_LINE.match(lines[number])),None)
    if last is not None and last<len(lines)-EXCERPT_LINES:lines=lines[:last+3]
    shown,size=[],0
    for line in reversed(lines):
        size+=len(line)
        if len(shown)==EXCERPT_LINES or size>EXCERPT_TEXT:break
        shown.append('| '+line)
    return '\n'.join(reversed(shown))


def run_captured(cmd,cwd,limit,with_limit=False,metadata=None):
    """Run with output drained through a pipe; only the tail, where runners print their summary, is kept in memory."""
    import threading
    from .processes import supervised_process
    from .validation_tier import TAIL_BYTES
    identity = None
    if metadata is not None:
        import hashlib
        identity = hashlib.sha256()
    read_end, write_end = os.pipe()
    tail = bytearray()
    size = 0
    complete = False

    def drain():
        nonlocal size, complete
        with os.fdopen(read_end, 'rb') as stream:
            for chunk in iter(lambda: stream.read1(65536), b''):
                size += len(chunk)
                if identity is not None:
                    identity.update(chunk)
                tail.extend(chunk)
                del tail[:-TAIL_BYTES]
            complete = True

    reader=threading.Thread(target=drain,daemon=True)
    reader.start()
    started = False
    try:
        status=supervised_process(cmd,cwd,False,limit,output=write_end).returncode
        started = True
    except subprocess.TimeoutExpired:
        started = True
        raise
    finally:
        os.close(write_end)
        reader.join(timeout=5)
        truncated = size > TAIL_BYTES
        if metadata is not None and started and complete and not reader.is_alive():
            metadata['output_digest'] = {'sha256': identity.hexdigest(), 'bytes': size, 'truncated': truncated}
    # A process that the command detached can hold the pipe open. All that the command itself wrote is read by now.
    if not complete and not reader.is_alive():
        raise OSError('check output could not be read completely')
    output = bytes(tail).decode('utf-8', 'replace')
    if with_limit:
        return status, output, truncated
    return status,output


def verify(args, quiet=False, cwd=None, split=False):
    from .validation import check_args
    # Contracts supply one argv array; only the wrapper has separators.
    groups=[list(args)]
    if split:
        groups=[[]]
        for arg in args:
            if arg=='--':groups.append([])
            else:groups[-1].append(arg)
    for group in groups:check_args(group)
    for group in groups:
        result=run_check(group,quiet=quiet,cwd=cwd)
        if result['code']:return result['code']
    return 0

