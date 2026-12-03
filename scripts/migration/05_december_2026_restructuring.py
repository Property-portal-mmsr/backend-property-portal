"""
One-Time Migration 05: December 2026 Team Restructuring (Effective Dec 1, 2026)

- Syncs schema only via ensure_period_schema_synced()
- Preserves existing 2026-12 configuration if already present in MySQL (never overwrites)
- Supports --rollback to revert the 2026-12 restructuring safely

Usage:
    python scripts/migration/05_december_2026_restructuring.py
    python scripts/migration/05_december_2026_restructuring.py --rollback
"""

import argparse
import os
import sys
from datetime import date

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

from app.database.database import SessionLocal
from app.models.employee import Employee
from app.models.team import Team
from app.models.period_config import (
    PeriodConfiguration,
    EmployeeEmploymentHistory,
    PeriodTeamAssignment,
    PeriodTargetConfiguration,
    PeriodTeamTargetConfiguration,
)
from app.services.eligibility_service import EligibilityService
from app.services.migration_seed_service import ensure_period_schema_synced, _find_emp_by_name
from app.utils.password import hash_password


def migrate_december_2026():
    ensure_period_schema_synced()
    db = SessionLocal()
    try:
        existing_dec = (
            db.query(PeriodConfiguration)
            .filter(PeriodConfiguration.period_code == "2026-12")
            .first()
        )
        if existing_dec:
            print("Period '2026-12' already exists in MySQL; preserving existing database records.")
            return

        all_employees = db.query(Employee).all()
        madhava_emp = _find_emp_by_name(all_employees, "Madhava R")
        arun_emp = _find_emp_by_name(all_employees, "Arun N")
        goutham_emp = _find_emp_by_name(all_employees, "Goutham N")
        kesava_emp = _find_emp_by_name(all_employees, "Kesava")

        team_madhav = db.query(Team).filter(Team.name == "Team Madhav").first()
        if team_madhav and team_madhav.active_until is None:
            team_madhav.active_until = date(2026, 11, 30)

        revival_team = db.query(Team).filter(Team.name == "Revival Team").first()
        if not revival_team and madhava_emp:
            revival_team = Team(
                name="Revival Team",
                leader_id=madhava_emp.id,
                active_from=date(2026, 12, 1),
                active_until=None,
                is_active=True,
                target=None,
            )
            db.add(revival_team)
            db.flush()

        team_arun = db.query(Team).filter(Team.name == "Team Arun").first()
        team_goutham = db.query(Team).filter(Team.name == "Team Goutham").first()
        team_kesava = db.query(Team).filter(Team.name == "Team Kesava").first()

        for csm_name in ("Arun N", "Goutham N", "Kesava"):
            csm_emp = _find_emp_by_name(all_employees, csm_name)
            if csm_emp:
                csm_emp.designation = "CSM"
                csm_emp.is_team_leader = True

        for asm_name, rm_mgr in (
            ("Chethan P", "Arun N"),
            ("Kalyan Kumar Reddy", "Goutham N"),
            ("Pritish Kumar Jena", "Kesava"),
        ):
            asm_emp = _find_emp_by_name(all_employees, asm_name)
            if asm_emp:
                asm_emp.designation = "ASM"
                asm_emp.reporting_manager = rm_mgr

        likitha_emp = _find_emp_by_name(all_employees, "Likitha")
        if likitha_emp:
            likitha_emp.reporting_manager = "Madhava R"

        lukman_emp = _find_emp_by_name(all_employees, "Lukmanul Hateem M A")
        if lukman_emp and (lukman_emp.status or "").upper() != "INACTIVE":
            EligibilityService.change_employee_employment_status(
                db=db,
                emp=lukman_emp,
                new_status="INACTIVE",
                effective_date=date(2026, 12, 1),
                employment_end_date=date(2026, 11, 30),
                reason="Inactive effective December 1, 2026 (Employment end date: November 30, 2026)",
                changed_by="Migration 05",
            )

        default_pwd = hash_password("Welcome@123")
        new_joiners = [
            ("MMSR42", "Anshuman Jena", "anshuman.jena@makemystay.ai", "Madhava R"),
            ("MMSR43", "Shaik Mahaboob Basha", "shaik.basha@makemystay.ai", "Arun N"),
            ("MMSR44", "Satrawada Bhaskar Theja", "bhaskar.theja@makemystay.ai", "Arun N"),
            ("MMSR45", "Chetanya Siri", "chetanya.siri@makemystay.ai", "Arun N"),
            ("MMSR46", "Kooraparthi Harshitha", "kooraparthi.harshitha@makemystay.ai", "Goutham N"),
        ]
        for emp_id, name, email, mgr in new_joiners:
            if not _find_emp_by_name(all_employees, name):
                emp = Employee(
                    emp_id=emp_id,
                    name=name,
                    email=email,
                    password=default_pwd,
                    password_hash=default_pwd,
                    role="EMPLOYEE",
                    designation="R.M",
                    department="Sales",
                    reporting_manager=mgr,
                    joining_date="2026-12-01",
                    status="ACTIVE",
                    must_change_password=True,
                    monthly_target=0.0,
                    is_team_leader=False,
                )
                db.add(emp)
                db.flush()
                all_employees.append(emp)
                db.add(
                    EmployeeEmploymentHistory(
                        employee_id=emp.id,
                        employment_start_date=date(2026, 12, 1),
                        employment_end_date=None,
                        employment_status="ACTIVE",
                        effective_date=date(2026, 12, 1),
                        reason="Joined December 1, 2026",
                        changed_by="Migration 05",
                    )
                )

        dec_period = PeriodConfiguration(
            period_code="2026-12",
            period_name="December 2026",
            start_date=date(2026, 12, 1),
            end_date=date(2026, 12, 31),
            month="2026-12",
            year=2026,
            period_type="FULL_MONTH",
            configuration_status="ACTIVE",
            approval_status="APPROVED",
            version=1,
            created_by="Migration 05",
        )
        db.add(dec_period)
        db.flush()

        team_specs = [
            (revival_team, madhava_emp, "Revival Team", ["Anshuman Jena", "Likitha"], {}),
            (
                team_arun,
                arun_emp,
                "Team Arun",
                [
                    "Dheeraj Yadav",
                    "Kuncha Pavani",
                    "Mounika Rudraraju",
                    "kaveri Gogoi",
                    "Chethan P",
                    "Shaik Mahaboob Basha",
                    "Satrawada Bhaskar Theja",
                    "Chetanya Siri",
                ],
                {"Chethan P": "ASM"},
            ),
            (
                team_goutham,
                goutham_emp,
                "Team Goutham",
                [
                    "Akhila G",
                    "Bavitha",
                    "Gyananjay",
                    "Joys",
                    "Kalyan Kumar Reddy",
                    "Kooraparthi Harshitha",
                ],
                {"Kalyan Kumar Reddy": "ASM"},
            ),
            (
                team_kesava,
                kesava_emp,
                "Team Keshav",
                [
                    "Ankit Prajapati",
                    "Vinod",
                    "Vinod Kumar",
                    "Pritish Kumar Jena",
                ],
                {"Pritish Kumar Jena": "ASM"},
            ),
        ]

        for t_obj, leader_obj, t_name, members, roles in team_specs:
            if not t_obj or not leader_obj:
                continue
            db.add(
                PeriodTeamTargetConfiguration(
                    period_id=dec_period.id,
                    team_id=t_obj.id,
                    team_leader_id=leader_obj.id,
                    team_name=t_name,
                    aggregate_target=None,
                    team_leader_incentive=None,
                    eligibility_percentage=100.0,
                )
            )
            for m_name in members:
                m_emp = _find_emp_by_name(all_employees, m_name)
                if not m_emp:
                    continue
                r_type = roles.get(m_emp.name, "RM")
                desig = "ASM" if r_type == "ASM" else (m_emp.designation or "R.M")
                db.add(
                    PeriodTeamAssignment(
                        period_id=dec_period.id,
                        employee_id=m_emp.id,
                        team_id=t_obj.id,
                        team_leader_id=leader_obj.id,
                        team_name=t_name,
                        designation=desig,
                        role_type=r_type,
                        effective_start_date=date(2026, 12, 1),
                        effective_end_date=date(2026, 12, 31),
                    )
                )
                db.add(
                    PeriodTargetConfiguration(
                        period_id=dec_period.id,
                        employee_id=m_emp.id,
                        assigned_target_amount=None,
                        target_type="INDIVIDUAL_RM",
                        approval_status="APPROVED",
                    )
                )

        db.commit()
        print("Migration 05 completed: December 2026 configuration inserted in MySQL.")
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def rollback_december_2026():
    db = SessionLocal()
    try:
        dec_period = (
            db.query(PeriodConfiguration)
            .filter(PeriodConfiguration.period_code == "2026-12")
            .first()
        )
        if dec_period:
            db.delete(dec_period)
        team_madhav = db.query(Team).filter(Team.name == "Team Madhav").first()
        if team_madhav and team_madhav.active_until == date(2026, 11, 30):
            team_madhav.active_until = None
        db.commit()
        print("Rollback completed: 2026-12 period removed and Team Madhav restored.")
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--rollback", action="store_true")
    args = parser.parse_args()
    if args.rollback:
        rollback_december_2026()
    else:
        migrate_december_2026()
