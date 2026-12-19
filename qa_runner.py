import subprocess,sys
failed=[]
for test in sys.argv[1:]:
    print('---',test,flush=True)
    try:
        p=subprocess.run([sys.executable,'-u',test],timeout=45,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
        print(p.stdout.decode('utf8','replace')[-800:],flush=True)
        if p.returncode: failed.append(test);print('FAILED',test,flush=True)
    except subprocess.TimeoutExpired: failed.append(test);print('TIMEOUT',test,flush=True)

if failed:sys.exit(1)
