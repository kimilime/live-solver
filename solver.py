import csv
import os
import sys
from datetime import datetime
from collections import Counter

# --- 0. 环境检测 ---
print("观演计划规划求解工具 by 天阶放想")
try:
    from ortools.sat.python import cp_model
    print("✅ Google OR-Tools 库已找到，脚本可以正常运行。")
except ImportError:
    print("❌ 错误：未找到 Google OR-Tools 库。")
    print("请先在您的终端中执行以下命令进行安装:")
    print("pip install ortools")
    sys.exit(1)

# --- 1. 数据处理 ---
def get_internal_test_data():
    raw_shows_case2 = [
        {'name': '演出A', 'date': '2025-11-11', 'price': '400', 'artist_list': '艺人A;青木阳菜;小林由依'},
        {'name': '演出B', 'date': '2025-11-12', 'price': '500', 'artist_list': '艺人B;Mirror, Mirror;艺人C'},
        {'name': '演出C', 'date': '2025-11-15', 'price': '400', 'artist_list': '艺人B;Mirror, Mirror;青木阳菜'},
        {'name': '演出D', 'date': '2025-12-01', 'price': '100', 'artist_list': '艺人X;艺人Y;艺人Z'}
    ]
    raw_targets_case2 = [
        {'artist': '青木阳菜', 'count': '1'},
        {'artist': '小林由依', 'count': '1'}, 
        {'artist': 'Mirror, Mirror', 'count': '1'}
    ]
    return raw_shows_case2, raw_targets_case2

def write_test_data_to_csv(raw_shows, raw_targets):
    print("...正在为您生成测试集 CSV 档案...")
    with open('show_list.csv', 'w', newline='', encoding='utf-8-sig') as f:
        writer = csv.DictWriter(f, fieldnames=raw_shows[0].keys())
        writer.writeheader()
        writer.writerows(raw_shows)
    with open('user_target.csv', 'w', newline='', encoding='utf-8-sig') as f:
        writer = csv.DictWriter(f, fieldnames=raw_targets[0].keys())
        writer.writeheader()
        writer.writerows(raw_targets)

def parse_raw_data(raw_shows, raw_targets):
    shows = []
    for i, row in enumerate(raw_shows):
        date_str = row['date']
        valid_formats = ['%Y-%m-%d', '%Y/%m/%d']
        is_valid_date = False
        for fmt in valid_formats:
            try:
                datetime.strptime(date_str, fmt)
                is_valid_date = True
                break
            except ValueError:
                continue
        
        if not is_valid_date:
            accepted_formats_str = "', '".join(fmt.replace('%Y', 'YYYY').replace('%m', 'MM').replace('%d', 'DD') for fmt in valid_formats)
            print(f"\n❌ 错误：数据源中的演出 '{row['name']}' 日期格式无效。")
            print(f"   无效日期为 '{date_str}'，可接受的格式为: '{accepted_formats_str}'。")
            sys.exit(1)

        processed_row = row.copy()
        processed_row['id'] = i 
        processed_row['price'] = float(processed_row['price'])
        original_artists = [artist.strip() for artist in processed_row['artist_list'].split(';')]
        processed_row['artist_list_original'] = original_artists
        processed_row['artist_list_processed'] = [artist.lower() for artist in original_artists]
        shows.append(processed_row)
    
    targets = {}
    for row in raw_targets:
        artist_original = row['artist'].strip()
        artist_processed = artist_original.lower()
        targets[artist_processed] = {'original': artist_original, 'count': int(row['count'])}
            
    return shows, targets

def load_data_from_csv():
    raw_shows = []
    with open('show_list.csv', 'r', encoding='utf-8-sig') as f:
        reader = csv.DictReader(f)
        for row in reader:
            raw_shows.append(row)
    raw_targets = []
    with open('user_target.csv', 'r', encoding='utf-8-sig') as f:
        reader = csv.DictReader(f)
        for row in reader:
            raw_targets.append(row)
    return parse_raw_data(raw_shows, raw_targets)

def display_inputs(shows, targets):
    print("\n" + "="*50)
    print("【您的观看需求】")
    for data in targets.values():
        print(f"- {data['original']}: 需要观看 {data['count']} 次")
    print("\n【可选择的演出列表】")
    for show in shows:
        print(f"- {show['name']} ({show['date']}) | 价格: {show['price']:.2f} | 阵容: {', '.join(show['artist_list_original'])}")
    print("="*50 + "\n")

# --- 2. 核心求解回调类 ---
class SolutionCollector(cp_model.CpSolverSolutionCallback):
    """一个回调类，用于在求解过程中收集所有找到的解。"""
    def __init__(self, variables, shows):
        cp_model.CpSolverSolutionCallback.__init__(self)
        self.__variables = variables
        self.__shows = shows
        self.solutions = []

    def on_solution_callback(self):
        solution = {'shows': [show for show in self.__shows if self.Value(self.__variables[show['id']]) == 1]}
        solution['total_shows'] = len(solution['shows'])
        solution['total_price'] = sum(s['price'] for s in solution['shows'])
        self.solutions.append(solution)

# --- 3. 结果格式化与输出 ---
def format_solution_details(solution, targets):
    output_lines = []
    target_artists_processed = set(targets.keys())
    
    sorted_shows = sorted(solution['shows'], key=lambda x: x['date'])
    
    for show in sorted_shows:
        hit_artists_processed = target_artists_processed.intersection(show['artist_list_processed'])
        hit_artists_original = [
            original_name for original_name in show['artist_list_original'] 
            if original_name.lower() in hit_artists_processed
        ]
        hit_string = ', '.join(sorted(hit_artists_original))
        line = f"    - {show['name']} ({show['date']}) [覆盖艺人: {hit_string}]"
        output_lines.append(line)
        
    date_counts = Counter(show['date'] for show in solution['shows'])
    if any(count > 1 for count in date_counts.values()):
        output_lines.append("    " + "-"*50)
        output_lines.append("    ! 日期冲突警告:")
        shows_by_date = {}
        for show in solution['shows']:
            if date_counts[show['date']] > 1:
                shows_by_date.setdefault(show['date'], []).append(show['name'])
        for date, shows_on_date in sorted(shows_by_date.items()):
            output_lines.append(f"    !  - {date} 有 {len(shows_on_date)} 场演出: {', '.join(shows_on_date)}")

    hit_summary = {artist: 0 for artist in target_artists_processed}
    for show in solution['shows']:
        for artist_processed in show['artist_list_processed']:
            if artist_processed in hit_summary:
                hit_summary[artist_processed] += 1
    

    summary_str = ", ".join([f"{targets[artist_proc]['original']}: {count}次" for artist_proc, count in sorted(hit_summary.items())])
    output_lines.append("    " + "-"*50)
    output_lines.append(f"    观看总结: {{{summary_str}}}")

    return "\n".join(output_lines)

def save_plan_to_file(all_solutions_by_level, targets, objective_type):
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"plan_{timestamp}.txt"
    with open(filename, 'w', encoding='utf-8') as f:
        f.write("="*50 + "\n")
        f.write("演出规划方案\n")
        f.write(f"生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
        f.write("="*50 + "\n\n")
        level_names = ["最优方案", "次优方案", "次次优方案"]
        for i, (level_value, level_data) in enumerate(all_solutions_by_level.items()):
            level_name = level_names[i] if i < len(level_names) else f"第{i+1}级别方案"
            if objective_type == 'shows':
                obj_display = f"总场数: {int(level_value)}"
            else:
                obj_display = f"总票价: {level_value / 100:.2f}"
            f.write(f"--- {level_name} ({obj_display}) ---\n")
            for j, sol in enumerate(level_data):
                f.write(f"\n  方案 {j+1} (总场数: {int(sol['total_shows'])}, 总票价: {sol['total_price']:.2f}):\n")
                details = format_solution_details(sol, targets)
                f.write(details + "\n")
    print(f"\n所有方案已保存至文件: {filename}")

# --- 4. 主程序 ---
def main():
    if os.path.exists('show_list.csv') and os.path.exists('user_target.csv'):
        print("💡 检测到外部 'show_list.csv' 和 'user_target.csv' 档案，将优先使用外部数据。")
        shows, targets = load_data_from_csv()
    else:
        print("⚠️ 未检测到外部 CSV 档案，进入内置测试用例模式。")
        raw_shows, raw_targets = get_internal_test_data()
        write_test_data_to_csv(raw_shows, raw_targets)
        shows, targets = load_data_from_csv()
    
    objective_type = ''
    while True:
        choice = input("请选择优化目标：\n  1. 最小场数\n  2. 最低总价\n请输入选项 (1 或 2): ")
        if choice in ['1', '2']:
            objective_type = 'shows' if choice == '1' else 'price'
            break
        else:
            print("无效输入，请重新输入。")
    
    display_inputs(shows, targets)
    
    all_solutions_by_level = {}
    level_counter = 0
    last_level_value = -1

    while True:
        level_name = "最优" if level_counter == 0 else "次优"
        print(f"--- 正在计算{level_name}方案... ---")

        # 阶段一
        model_phase1 = cp_model.CpModel()
        show_vars = {show['id']: model_phase1.NewBoolVar(f"show_{show['id']}") for show in shows}
        
        target_artists_set_processed = set(targets.keys())
        for show in shows:
            if target_artists_set_processed.isdisjoint(show['artist_list_processed']):
                model_phase1.Add(show_vars[show['id']] == 0)

        for artist_processed, data in targets.items():
            required_count = data['count']
            model_phase1.Add(sum(show_vars[show['id']] for show in shows if artist_processed in show['artist_list_processed']) >= required_count)
        
        if objective_type == 'shows':
            objective_expr = sum(show_vars.values())
        else:
            objective_expr = sum(int(show['price'] * 100) * show_vars[show['id']] for show in shows)
        
        model_phase1.Minimize(objective_expr)
        
        if last_level_value != -1:
            model_phase1.Add(objective_expr > int(last_level_value))

        solver_phase1 = cp_model.CpSolver()
        status_phase1 = solver_phase1.Solve(model_phase1)
        
        if status_phase1 not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            print("抱歉，根据您的需求，找不到任何可行的方案。" if level_counter == 0 else "没有更多级别的方案了。")
            break
        
        current_level_value = solver_phase1.ObjectiveValue()

        # 阶段二
        model_phase2 = cp_model.CpModel()
        show_vars_p2 = {show['id']: model_phase2.NewBoolVar(f"show_{show['id']}") for show in shows}

        for show in shows:
            if target_artists_set_processed.isdisjoint(show['artist_list_processed']):
                model_phase2.Add(show_vars_p2[show['id']] == 0)

        for artist_processed, data in targets.items():
            required_count = data['count']
            model_phase2.Add(sum(show_vars_p2[show['id']] for show in shows if artist_processed in show['artist_list_processed']) >= required_count)

        if objective_type == 'shows':
            objective_expr_p2 = sum(show_vars_p2.values())
        else:
            objective_expr_p2 = sum(int(show['price'] * 100) * show_vars_p2[show['id']] for show in shows)

        model_phase2.Add(objective_expr_p2 == int(current_level_value))

        solver_phase2 = cp_model.CpSolver()
        solution_collector = SolutionCollector(show_vars_p2, shows)
        solver_phase2.parameters.enumerate_all_solutions = True
        solver_phase2.Solve(model_phase2, solution_collector)
        
        solutions = solution_collector.solutions
        all_solutions_by_level[current_level_value] = solutions
        last_level_value = current_level_value
        
        if objective_type == 'shows':
            print(f"\n已找到 {len(solutions)} 个{level_name}方案，都需要观看 {int(current_level_value)} 场演出:")
        else:
            print(f"\n已找到 {len(solutions)} 个{level_name}方案，最低总价为 {current_level_value / 100:.2f} 元:")
        
        for i, sol in enumerate(solutions):
            if objective_type == 'price':
                 sol['total_price'] = current_level_value / 100
            print(f"\n  方案 {i+1} (总场数: {int(sol['total_shows'])}, 总票价: {sol['total_price']:.2f}):")
            details = format_solution_details(sol, targets)
            print(details)

        while True:
            next_action = input("\n操作选择：\n  1. 寻找下一级别的次优方案\n  2. 结束并保存方案\n请输入选项 (1 或 2): ").strip()
            if next_action in ['1', '2']:
                break
            else:
                print("无效输入，请重新输入。")
        
        if next_action == '2':
            break
            
        level_counter += 1

    if all_solutions_by_level:
        save_plan_to_file(all_solutions_by_level, targets, objective_type)

if __name__ == "__main__":
    main()