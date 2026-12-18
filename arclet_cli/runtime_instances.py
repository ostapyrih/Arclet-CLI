"""Manage Runtime server templates and instances as the project owner."""
import argparse
import json
from urllib import error, parse
from .developer_cli import DEFAULT_NETWORK, CredentialStore, origin, post

def _version(label):
    parts=label.split(".")
    if len(parts)!=3 or any(not p.isascii() or not p.isdecimal() or len(p)>3 or int(p)>255 for p in parts):
        raise argparse.ArgumentTypeError("version must be major.minor.patch (0..255)")
    a,b,c=map(int,parts)
    return (a<<16)|(b<<8)|c

def main(argv=None):
    p=argparse.ArgumentParser(prog="arclet runtime",description=__doc__)
    p.add_argument("--network",default=DEFAULT_NETWORK,help="Exact Network origin for the target environment")
    p.add_argument("--project",required=True)
    ops=p.add_subparsers(dest="action",required=True)
    ops.add_parser("list")
    configure=ops.add_parser("configure")
    configure.add_argument("template")
    configure.add_argument("--version",required=True,type=_version)
    configure.add_argument("--seats",type=int,required=True)
    configure.add_argument("--limit",type=int,default=2)
    configure.add_argument("--idle-seconds",type=int,default=120)
    configure.add_argument("--allow-players",action="store_true")
    configure.add_argument("--on-demand",action="store_true")
    configure.add_argument("--always-on",action="store_true")
    start=ops.add_parser("start")
    start.add_argument("template")
    start.add_argument("key")
    for action in ("stop","restart","events","retire"):
        command=ops.add_parser(action)
        command.add_argument("id",type=int)
        if action=="retire":
            command.add_argument("--yes",action="store_true",required=True)
    args=p.parse_args(argv)
    try:
        base=origin(args.network)
        token=CredentialStore(base).read()
        if not token:
            raise ValueError("sign in first with arclet login")
        query={"action":args.action}
        if args.action=="configure":
            query["spec"]={"template":args.template,"version":args.version,"seats":args.seats,"limit":args.limit,
                           "allowPlayers":args.allow_players,"autostart":args.on_demand,
                           "alwaysOn":args.always_on,"idleSeconds":args.idle_seconds}
        elif args.action=="start":
            query.update(template=args.template,key=args.key)
        elif hasattr(args,"id"):
            query["id"]=args.id
        with post(base,"/api/v1/developer/runtime/"+parse.quote(args.project,safe=""),
                  json.dumps(query).encode(),Authorization="Bearer "+token) as response:
            print(json.dumps(json.load(response),ensure_ascii=False,indent=2))
        return 0
    except error.HTTPError as exc:
        p.exit(1,f"Runtime request denied ({exc.code}). Check project ownership, policy and worker status.\n")
    except (ValueError,error.URLError) as exc:
        p.exit(1,f"{exc}\n")

if __name__=="__main__":
    raise SystemExit(main())
