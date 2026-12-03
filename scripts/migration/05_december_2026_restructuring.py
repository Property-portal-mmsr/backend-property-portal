"""
One-Time Migration 05: December 2026 First Half & Second Half Restructuring (Effective Dec 1, 2026)

- Syncs schema only via ensure_period_schema_synced()
- Preserves existing 2026-12-H1 / 2026-12-H2 configurations if already present in MySQL
- Preserves all November and earlier historical records untouched
- Supports --rollback to revert the 2026-12-H1 / 2026-12-H2 restructuring safely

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
    PeriodIncentiveConfiguration,
    PeriodTeamTargetConfiguration,
    PeriodEmployeeExclusion,
    ConfigurationAuditHistory,
)
from app.services.eligibility_service import EligibilityService
from app.services.migration_seed_service import ensure_period_schema_synced, _find_emp_by_name
from app.utils.password import hash_password


def migrate_december_2026():
    ensure_period_schema_synced()
    db = SessionLocal()
    try:
        existing_h1 = (
            db.query(PeriodConfiguration)
            .filter(PeriodConfiguration.period_code == "2026-12-H1")
            .first()
        )
        existing_h2 = (
            db.query(PeriodConfiguration)
            .filter(PeriodConfiguration.period_code == "2026-12-H2")
            .first()
        )
        if existing_h1 and existing_h2:
            print("Periods '2026-12-H1' and '2026-12-H2' already exist in MySQL; preserving existing records.")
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

        # Remove any legacy full-month 2026-12 placeholder if present before splitting into H1/H2
        legacy_full = (
            db.query(PeriodConfiguration)
            .filter(PeriodConfiguration.period_code == "2026-12")
            .first()
        )
        if legacy_full:
            from app.models.period_config import PeriodEmployeeExclusion, PerformanceCalculationRecord
            db.query(PeriodEmployeeExclusion).filter(PeriodEmployeeExclusion.period_id == legacy_full.id).delete(synchronize_session=False)
            db.query(PerformanceCalculationRecord).filter(PerformanceCalculationRecord.period_id == legacy_full.id).delete(synchronize_session=False)
            db.delete(legacy_full)
            db.flush()

        if not existing_h1:
            h1_period = PeriodConfiguration(
                period_code="2026-12-H1",
                period_name="December 2026 First Half",
                start_date=date(2026, 12, 1),
                end_date=date(2026, 12, 15),
                month="2026-12",
                year=2026,
                period_type="FIRST_HALF",
                configuration_status="ACTIVE",
                approval_status="APPROVED",
                version=1,
                created_by="Migration 05",
            )
            db.add(h1_period)
            db.flush()

            # (team_obj, leader_emp, team_display_name, agg_target, csm_incentive, [(emp_name, target, incentive, role_type)])
            h1_team_specs = [
                (
                    team_goutham,
                    goutham_emp,
                    "Team Gowtham",
                    265000.0,
                    16000.0,
                    [
                        ("Bavitha", 50000.0, 10000.0, "RM"),
                        ("Gyananjay", 45000.0, 9000.0, "RM"),
                        ("Joys", 50000.0, 10000.0, "RM"),
                        ("Akhila G", 50000.0, 10000.0, "RM"),
                        ("Kooraparthi Harshitha", 20000.0, 6000.0, "RM"),
                        ("Kalyan Kumar Reddy", 50000.0, 12500.0, "ASM"),
                    ],
                ),
                (
                    team_arun,
                    arun_emp,
                    "Team Arun",
                    240000.0,
                    16000.0,
                    [
                        ("Mounika Rudraraju", 50000.0, 10000.0, "RM"),
                        ("Kuncha Pavani", 50000.0, 10000.0, "RM"),
                        ("Dheeraj Yadav", 50000.0, 10000.0, "RM"),
                        ("Satrawada Bhaskar Theja", 15000.0, 3000.0, "RM"),
                        ("Shaik Mahaboob Basha", 15000.0, 3000.0, "RM"),
                        ("Chethan P", 60000.0, 14000.0, "ASM"),
                    ],
                ),
                (
                    team_kesava,
                    kesava_emp,
                    "Team Kesava",
                    240000.0,
                    16000.0,
                    [
                        ("Vinod", 70000.0, 14000.0, "RM"),
                        ("Ankit Prajapati", 50000.0, 10000.0, "RM"),
                        ("Vinod Kumar", 50000.0, 10000.0, "RM"),
                        ("Pritish Kumar Jena", 70000.0, 14000.0, "ASM"),
                    ],
                ),
                (
                    revival_team,
                    madhava_emp,
                    "Revival Team",
                    100000.0,
                    16000.0,
                    [
                        ("Likitha", 70000.0, 14000.0, "RM"),
                        ("Anshuman Jena", 30000.0, 5000.0, "RM"),
                    ],
                ),
            ]

            for t_obj, leader_obj, t_name, agg_tgt, csm_inc, members in h1_team_specs:
                if not t_obj or not leader_obj:
                    continue
                db.add(
                    PeriodTeamTargetConfiguration(
                        period_id=h1_period.id,
                        team_id=t_obj.id,
                        team_leader_id=leader_obj.id,
                        team_name=t_name,
                        aggregate_target=agg_tgt,
                        team_leader_incentive=csm_inc,
                        eligibility_percentage=100.0,
                    )
                )
                for m_name, m_tgt, m_inc, r_type in members:
                    m_emp = _find_emp_by_name(all_employees, m_name)
                    if not m_emp:
                        raise RuntimeError(f"Employee '{m_name}' not found for 2026-12-H1")
                    desig = "ASM" if r_type == "ASM" else (m_emp.designation or "R.M")
                    db.add(
                        PeriodTeamAssignment(
                            period_id=h1_period.id,
                            employee_id=m_emp.id,
                            team_id=t_obj.id,
                            team_leader_id=leader_obj.id,
                            team_name=t_name,
                            designation=desig,
                            role_type=r_type,
                            effective_start_date=date(2026, 12, 1),
                            effective_end_date=date(2026, 12, 15),
                        )
                    )
                    db.add(
                        PeriodTargetConfiguration(
                            period_id=h1_period.id,
                            employee_id=m_emp.id,
                            assigned_target_amount=m_tgt,
                            configured_incentive_amount=m_inc,
                            target_type="INDIVIDUAL_RM",
                            approval_status="APPROVED",
                        )
                    )

            # CSM Incentive rule (100% Team Target -> ₹16,000); RM incentives are configured per-employee on PeriodTargetConfiguration
            db.add(
                PeriodIncentiveConfiguration(
                    period_id=h1_period.id,
                    incentive_type="TEAM_LEADER",
                    slab_label="100% Team Target -> ₹16,000",
                    achievement_threshold=100.0,
                    incentive_amount=16000.0,
                    eligibility_conditions="TEAM_TARGET_PCT",
                    calculation_method="FIXED_SLAB",
                    priority=1,
                    active_status=True,
                )
            )

        if not existing_h2:
            # Independent Second Half period ready for future admin configuration (zero assumed values)
            h2_period = PeriodConfiguration(
                period_code="2026-12-H2",
                period_name="December 2026 Second Half",
                start_date=date(2026, 12, 16),
                end_date=date(2026, 12, 31),
                month="2026-12",
                year=2026,
                period_type="SECOND_HALF",
                configuration_status="ACTIVE",
                approval_status="DRAFT",
                version=1,
                created_by="Migration 05",
            )
            db.add(h2_period)
            db.flush()

        # Exclude kaveri Gogoi from December 2026 H1 & H2 without deleting or deactivating her employee record
        kaveri_emp = _find_emp_by_name(all_employees, "kaveri Gogoi")
        if kaveri_emp:
            for dec_p in (
                db.query(PeriodConfiguration)
                .filter(PeriodConfiguration.period_code.in_(["2026-12-H1", "2026-12-H2"]))
                .all()
            ):
                exists_excl = (
                    db.query(PeriodEmployeeExclusion)
                    .filter(
                        PeriodEmployeeExclusion.period_id == dec_p.id,
                        PeriodEmployeeExclusion.employee_id == kaveri_emp.id,
                    )
                    .first()
                )
                if not exists_excl:
                    db.add(
                        PeriodEmployeeExclusion(
                            period_id=dec_p.id,
                            employee_id=kaveri_emp.id,
                            reason="Excluded from December 2026 without deleting employee record",
                        )
                    )

        db.commit()
        print("Migration 05 completed: December 2026 H1 & H2 configurations inserted in MySQL.")
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def rollback_december_2026():
    db = SessionLocal()
    try:
        for code in ("2026-12-H1", "2026-12-H2", "2026-12"):
            p = (
                db.query(PeriodConfiguration)
                .filter(PeriodConfiguration.period_code == code)
                .first()
            )
            if p:
                db.delete(p)
        team_madhav = db.query(Team).filter(Team.name == "Team Madhav").first()
        if team_madhav and team_madhav.active_until == date(2026, 11, 30):
            team_madhav.active_until = None
        db.commit()
        print("Rollback completed: December 2026 periods removed and Team Madhav restored.")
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
