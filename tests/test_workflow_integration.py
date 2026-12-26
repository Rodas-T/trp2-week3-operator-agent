def test_workflow_integrates_with_real_operator(operator, prospects):
    from sales_operator.workflow import run_sales_workflow
    result = run_sales_workflow(operator, workflow_id='integration-test-001', prospect_id=prospects[0], product_id='prod_action_guard')
    assert result['research']['status'] == 'completed'
    assert result['strategy']['status'] == 'completed'
    assert result['research']['agent_id'] == 'research_agent'
    assert result['strategy']['agent_id'] == 'sales_strategy_agent'
