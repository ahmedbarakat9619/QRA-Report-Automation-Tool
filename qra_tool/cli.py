"""Command line interface.

  python -m qra_tool init  STUDY.psux  "Study Input.xlsx"  [--rrp IR_Ranking.xlsx]
  python -m qra_tool run   STUDY.psux  "Study Input.xlsx"  OUTPUT_DIR [--rrp ...] [--templates DIR]
                           [--base-report PREVIOUS_REPORT.docx] [--project STUDY.qraproj] [--report REPORT_TO_CHECK.docx]
  python -m qra_tool project STUDY.qraproj        (generate everything from a project saved by the application)
  python -m qra_tool frequencies "Study Input.xlsx"      (leak frequencies only)
"""
import argparse
import sys

from . import __version__


def main(argv=None):
    ap = argparse.ArgumentParser(prog='qra_tool', description=f'QRA / FERA report automation {__version__}')
    sub = ap.add_subparsers(dest='cmd', required=True)

    a = sub.add_parser('init', help='create the study input workbook pre-filled from the SAFETI model')
    a.add_argument('psux')
    a.add_argument('input_xlsx')
    a.add_argument('--rrp', help='SAFETI risk ranking export (.xlsx) to list the RRPs')

    b = sub.add_parser('run', help='generate appendices, report tables, data workbook and QA findings')
    b.add_argument('psux')
    b.add_argument('input_xlsx')
    b.add_argument('out_dir')
    b.add_argument('--rrp', help='SAFETI risk ranking point export (.xlsx)')
    b.add_argument('--templates', help='folder with previous appendices (APPENDIX E/F/G ... .docx) used as templates')
    b.add_argument('--report', help='Word report to check (typos, values vs SAFETI results)')
    b.add_argument('--base-report', help='previous report in the company format, used to build the new report')
    b.add_argument('--project', help='project file (.qraproj) with identity, figures and report settings')

    d = sub.add_parser('project', help='generate all outputs from a .qraproj project file')
    d.add_argument('project')

    c = sub.add_parser('frequencies', help='print leak frequencies per section from the input workbook')
    c.add_argument('input_xlsx')

    args = ap.parse_args(argv)
    if args.cmd == 'init':
        from .inputs import create_input_workbook
        from .safeti.psux import Psux
        rrp_names = None
        if args.rrp:
            from .safeti.rrp_report import parse_rrp_report
            rrp_names = list(parse_rrp_report(args.rrp))
        create_input_workbook(args.input_xlsx, Psux(args.psux), rrp_names)
        print(f'Created {args.input_xlsx} - fill report names, frequencies basis, parts count and manning.')
    elif args.cmd == 'run':
        from .pipeline import run
        res = run(args.psux, args.input_xlsx, args.out_dir, args.rrp, args.templates, args.report,
                  base_report=args.base_report, project_file=args.project)
        return 1 if any(f.severity == 'ERROR' for f in res['findings']) else 0
    elif args.cmd == 'project':
        from .pipeline import generate
        from .project import Project
        files, R = generate(Project.load(args.project))
        for k, v in files.items():
            print(f'{k}: {v}')
        return 1 if any(f.severity == 'ERROR' for f in R.findings) else 0
    elif args.cmd == 'frequencies':
        from .inputs import read_input_workbook
        from .report.tables import leak_frequencies, HOLE_CATEGORIES
        inp = read_input_workbook(args.input_xlsx)
        rows, _ = leak_frequencies(inp['sections'], inp['parts'], str(inp['settings'].get('IOGP 434-01 period') or '2006-2015'))
        print(f"{'Section':40s}" + ''.join(f'{c:>11s}' for c in HOLE_CATEGORIES + ['Total']))
        for r in rows:
            print(f"{r['Section'][:40]:40s}" + ''.join(f'{r[c]:11.2E}' for c in HOLE_CATEGORIES + ['Total']))
    return 0


if __name__ == '__main__':
    sys.exit(main())
